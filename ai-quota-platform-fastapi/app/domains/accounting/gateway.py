"""
Gateway admission boundary for canonical identity and QUOTA-EQ preflight.

网关入口与编排（估值、非流式处理、流式句柄）.

主链路：鉴权 → 额度预冻结 → 账户选择 → 上游转发 → 响应处理 → 额度结算。
"""

# 模块说明：实现 gateway 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 状态机只消费不可变准入映射，不再引用旧目录估值对象。
from collections.abc import Mapping

# 装配 dataclass, field 依赖，使 gateway 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 json 依赖，使 gateway 使用标准接口完成其职责
import json

# 装配 time 依赖，使 gateway 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 gateway 使用标准接口完成其职责
from typing import Any

# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingError,
    NormalizedQuantitySnapshot,
    RawUsageSnapshot,
    UsageNormalizationResult,
)

# 每条流只复用冻结指针的分段；实际金额与证据仍按当前帧独立验证。
from app.domains.accounting.gateway_runtime import (
    RETRY_TARGET_UNAVAILABLE,
    ConsumptionDisposition,
    GatewayStateError,
    GatewayStateMachine,
    RequestLifecycleStatus,
)

# 复用共享边界 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import (
    extract_raw_usage,
    normalize_raw_usage,
)

# 复用共享边界 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit


# 业务意图：网关可映射 HTTP 的业务错误。
class GatewayError(RuntimeError):
    """网关可映射 HTTP 的业务错误。"""

    # 业务意图：保存错误码与 HTTP 状态码。
    def __init__(
        self,
        code: str,
        message: str | None = None,
        *,
        status_code: int = 409,
        retry_after: int | None = None,
        details: dict[str, int] | None = None,
    ) -> None:
        """保存错误码与 HTTP 状态码。"""
        # 保留稳定 code/status，调用层据此生成协议错误体和重试提示。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 准备 self.retry_after，作为当前流程的中间状态或输出数据。
        self.retry_after = retry_after
        # 准备 self.details，作为当前流程的中间状态或输出数据。
        self.details = details
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message or code)

    # 业务意图：从会计域异常映射为 GatewayError。
    @classmethod
    def from_accounting(cls, error: AccountingError) -> GatewayError:
        """从会计域异常映射为 GatewayError。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(error.code, status_code=error.status_code)


# 业务意图：上游响应不可用或协议错误。
class UpstreamResponseError(GatewayError):
    """上游响应不可用或协议错误。"""

    # 业务意图：保存上游状态与消息。
    def __init__(
        self,
        status_code: int,
        body: bytes,
        headers: dict[str, str],
        *,
        enterprise_id: int | None = None,
        provider_id: int | None = None,
    ) -> None:
        """保存上游状态与消息。"""
        # body/headers 原样保留，代理层可以尽量透传 provider 的错误详情。
        self.upstream_status = status_code
        # 映射归属绑定最后一次实际派发的供应商，不能从客户端 model 或请求头推导。
        self.enterprise_id = enterprise_id
        # 保存 self.provider_id 的阶段状态，供 __init__ 后续判断与输出复用
        self.provider_id = provider_id
        # 准备 self.body，作为当前流程的中间状态或输出数据。
        self.body = body
        # 准备 self.headers，作为当前流程的中间状态或输出数据。
        self.headers = headers
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__("upstream_error", status_code=status_code if 400 <= status_code <= 599 else 502)


# 业务意图：准入前的 token/费用估算结果。
@dataclass(frozen=True)
class TokenEstimate:
    """准入前的 token/费用估算结果。"""

    # 准备 input_tokens，作为当前流程的中间状态或输出数据。
    input_tokens: int
    # 准备 output_tokens，作为当前流程的中间状态或输出数据。
    output_tokens: int
    # 准备 cache_read_tokens，作为当前流程的中间状态或输出数据。
    cache_read_tokens: int = 0
    # 准备 cache_creation_tokens，作为当前流程的中间状态或输出数据。
    cache_creation_tokens: int = 0
    # 准备 reasoning_tokens，作为当前流程的中间状态或输出数据。
    reasoning_tokens: int = 0

    # 业务意图：校验估算字段非负并规范化。
    def __post_init__(self) -> None:
        """校验估算字段非负并规范化。"""
        # 所有估算维度都必须是非负整数，防止 reserve 计算被异常输入放大/绕过。
        for name in (
            "input_tokens",
            "output_tokens",
            "cache_read_tokens",
            "cache_creation_tokens",
            "reasoning_tokens",
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # bool 虽是 int 子类，但不代表合法 token 数量。
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{name} must be a non-negative integer")

    # 业务意图：将估算转换为 NormalizedQuantitySnapshot。
    def normalized_quantities(self) -> NormalizedQuantitySnapshot:
        """将估算转换为 NormalizedQuantitySnapshot。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return NormalizedQuantitySnapshot(
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            cache_read_tokens=self.cache_read_tokens,
            cache_creation_tokens=self.cache_creation_tokens,
            reasoning_tokens=self.reasoning_tokens,
            per_request=1,
        )


# 业务意图：非流式网关响应包装（状态、头、体、usage）.
@dataclass(frozen=True)
class GatewayResponse:
    """非流式网关响应包装（状态、头、体、usage）."""

    # 准备 data，作为当前流程的中间状态或输出数据。
    data: Any
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code: int = 200
    # 调用 field 获取 headers，供后续业务分支继续处理。
    headers: dict[str, str] = field(default_factory=dict)
    # 响应映射只使用实际供应商归属，不暴露或改写记账证据。
    enterprise_id: int | None = None
    # 保存 provider_id 的阶段状态，供 gateway 后续判断与输出复用
    provider_id: int | None = None


def upstream_payload_failed(payload: Any) -> bool:
    """Recognize explicit protocol errors without interpreting provider message text."""
    # 根据 isinstance、payload、dict 识别可提前完成的路径，避免继续执行后续步骤
    if not isinstance(payload, dict):
        # 将 此分支约定的值 交还调用方，作为 upstream_payload_failed 的处理结果
        return False
    # 经 payload.get 取得 response，供 upstream_payload_failed 后续步骤使用
    response = payload.get("response")
    # 将 payload.get、isinstance、response、dict、response.get 交还调用方，作为 upstream_payload_failed 的处理结果
    return (
        payload.get("error") is not None
        or payload.get("type") in ("error", "response.failed", "response.incomplete", "response.cancelled")
        or payload.get("status") in ("failed", "incomplete", "cancelled")
        or (
            isinstance(response, dict)
            and (response.get("error") is not None or response.get("status") in ("failed", "incomplete", "cancelled"))
        )
    )


class StreamUsageAccumulator:
    """
    Extract a terminal usage payload without modifying streamed bytes.

    SSE 流式 usage 累计器：解析 data 行与 [DONE]。
    """

    # 业务意图：初始化 SSE 行缓冲与 usage 累计状态。
    def __init__(
        self,
        protocol: str,
    ) -> None:
        """初始化 SSE 行缓冲与 usage 累计状态。"""
        # 准备 self.protocol，作为当前流程的中间状态或输出数据。
        self.protocol = protocol

        # 复用共享边界 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
        from app.domains.accounting.service_tier_observation import ServiceTierObserver

        # 经 ServiceTierObserver 取得 self.service_tier_observer，供 __init__ 后续步骤使用
        self.service_tier_observer = ServiceTierObserver(protocol)
        # 保留未完成行的原始字节，避免网络分片切开 UTF-8 字符时提前丢弃半个字符。
        self._buffer = bytearray()
        self._after_cr = False
        self._anthropic_output = False
        self._invalid_usage = False
        # 保存 self._stream_done 的阶段状态，供 __init__ 后续判断与输出复用
        self._stream_done = False
        # Later usage/terminator frames must not erase an earlier provider error.
        self.has_upstream_error = False
        # Health recovery needs this protocol's completion event, independently of usage or HTTP EOF.
        self.has_completed_response = False
        # 保存 self.first_content_at 的阶段状态，供 __init__ 后续判断与输出复用
        self.first_content_at: float | None = None
        # 此位置之前已确认没有未消费换行；新增分片只搜索尚未检查的后缀。
        self._scan_from = 0
        # 为 __init__ 固定 self._pending_data 的成员与顺序，后续处理以此集合为边界
        self._pending_data: list[str] = []
        # 保存 self._pending_data_bytes 的阶段状态，供 __init__ 后续判断与输出复用
        self._pending_data_bytes = 0
        # 保存 self._max_event_bytes 的阶段状态，供 __init__ 后续判断与输出复用
        self._max_event_bytes = settings.UPSTREAM_SSE_EVENT_MAX_BYTES
        # 准备 self._payload，作为当前流程的中间状态或输出数据。
        self._payload: dict[str, Any] | None = None
        # 准备 self._evidence_payload，作为当前流程的中间状态或输出数据。
        self._evidence_payload: dict[str, Any] | None = None

    # 业务意图：返回当前已解析的 usage 映射（若有）.
    @property
    def usage(self) -> UsageNormalizationResult | None:
        """返回当前已解析的 usage 映射（若有）."""
        # 没有完整 usage payload 时不尝试猜测终态用量。
        if self._payload is None or self._invalid_usage:
            return None
        if self.protocol == "anthropic_messages" and not (self.has_completed_response and self._anthropic_output):
            return None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 对最新 payload 做一次统一协议提取/归一化，缓存只保存证据帧。
            return normalize_raw_usage(extract_raw_usage(self._payload, self.protocol))
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (ValueError, TypeError, ArithmeticError):
            return None

    @property
    def payload(self) -> dict[str, Any] | None:
        """Return the final bounded JSON frame used as native evidence."""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return dict(self._evidence_payload) if self._evidence_payload is not None else None

    # 业务意图：喂入字节块，按行解析 SSE data 帧。
    @property
    def incomplete_usage(self) -> dict[str, Any] | None:
        """Retain only counters when the protocol terminal event is absent or inconsistent."""
        from app.domains.accounting.normalization import partial_counters

        return partial_counters(self._payload or self._evidence_payload, self.protocol)

    def feed(self, chunk: bytes) -> None:
        """喂入字节块，按行解析 SSE data 帧。"""
        # 只追加字节，不反复拼接、解码未完成的整行；完整行仍交给原协议逻辑处理。
        # Normalize terminators before decoding. A CR at a chunk boundary already ended
        # the line, so swallow just the LF of a split CRLF, including across empty chunks.
        if not chunk:
            return
        if self._after_cr and chunk.startswith(b"\n"):
            chunk = chunk[1:]
        self._after_cr = chunk.endswith(b"\r")
        self._buffer.extend(chunk.replace(b"\r\n", b"\n").replace(b"\r", b"\n"))
        # 保存 consumed 的阶段状态，供 feed 后续判断与输出复用
        consumed = 0
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐段搜索新字节，每个换行只发现一次，避免碎片越多旧前缀重扫越多。
            while (end := self._buffer.find(b"\n", self._scan_from)) >= 0:
                # 双 LF 的空行不承载 data，省去切片和解码；非空行保留完整 UTF-8/strip 兼容。
                if end - consumed > self._max_event_bytes:
                    # 通过 self._buffer.clear 维护 feed 的阶段集合，使后续成员处理基于最新状态
                    self._buffer.clear()
                    # 保存 self._scan_from, consumed 的阶段状态，供 feed 后续判断与输出复用
                    self._scan_from = consumed = 0
                    # 通过 self._pending_data.clear 维护 feed 的阶段集合，使后续成员处理基于最新状态
                    self._pending_data.clear()
                    # 保存 self._pending_data_bytes 的阶段状态，供 feed 后续判断与输出复用
                    self._pending_data_bytes = 0
                    # 终止 feed 此条失败路径，将异常交给调用方决定后续处理
                    raise ValueError("SSE event exceeds the upstream response budget")
                # 保存 line 的阶段状态，供 feed 后续判断与输出复用
                line = self._buffer[consumed:end].decode("utf-8", errors="ignore") if end > consumed else ""
                # 保存 consumed 的阶段状态，供 feed 后续判断与输出复用
                consumed = end + 1
                # 保存 self._scan_from 的阶段状态，供 feed 后续判断与输出复用
                self._scan_from = consumed
                # 空行仍推进消费边界，只跳过原本必定直接返回的协议处理。
                if line or self._pending_data:
                    # 调用 self._consume_line 完成 feed 此阶段的边界操作
                    self._consume_line(line.strip())
            # 未找到换行的尾部留到下次继续拼接，但不用再次从头搜索。
            self._scan_from = len(self._buffer)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 批量移除前缀，避免逐行复制剩余内容；协议处理抛错也保留原先已消费行的边界。
            if consumed:
                # 删除 self._buffer[:consumed]
                del self._buffer[:consumed]
                # 推进 self._scan_from 的累计状态，让后续判定包含本轮处理结果
                self._scan_from -= consumed

        # 依据 self._max_event_bytes、len、self._buffer 区分处理路径，保证 feed 只执行适用分支
        if len(self._buffer) > self._max_event_bytes:
            # 通过 self._buffer.clear 维护 feed 的阶段集合，使后续成员处理基于最新状态
            self._buffer.clear()
            # 保存 self._scan_from 的阶段状态，供 feed 后续判断与输出复用
            self._scan_from = 0
            # 终止 feed 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("SSE event exceeds the upstream response budget")

    # 业务意图：流结束时冲刷残留行并返回最终 usage。
    def finish(self) -> UsageNormalizationResult | None:
        """流结束时冲刷残留行并返回最终 usage。"""
        # 结束时才解码无换行的尾行；真正非法/残缺 UTF-8 仍沿用 ignore，重复 finish 语义不变。
        line = self._buffer.decode("utf-8", errors="ignore").strip()
        # 通过 self._buffer.clear 维护 finish 的阶段集合，使后续成员处理基于最新状态
        self._buffer.clear()
        # 保存 self._scan_from 的阶段状态，供 finish 后续判断与输出复用
        self._scan_from = 0
        # 依据 line 区分处理路径，保证 finish 只执行适用分支
        if line:
            # 调用 self._consume_line 完成 finish 此阶段的边界操作
            self._consume_line(line)
        # 调用 self._flush_pending_data 完成 finish 此阶段的边界操作
        self._flush_pending_data()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.usage

    # 业务意图：解析单行 SSE.
    def _consume_line(self, line: str) -> None:
        """
        解析单行 SSE.

        识别 data: 前缀、[DONE] 结束帧、error 帧，以及内嵌 usage 字段
        （OpenAI chunk / Anthropic message_delta 等协议差异在此消化）。
        """
        # The protocol terminator fences usage and tier evidence; bytes still relay unchanged.
        if self._stream_done:
            # 在 _consume_line 此路径结束处理，避免落入后续不适用的操作
            return
        # 依据 self._pending_data、line 区分处理路径，保证 _consume_line 只执行适用分支
        if not line and self._pending_data:
            # 调用 self._flush_pending_data 完成 _consume_line 此阶段的边界操作
            self._flush_pending_data()
            # 在 _consume_line 此路径结束处理，避免落入后续不适用的操作
            return
        # 仅处理 SSE data: 行；event/id 行忽略
        if not line.startswith("data:"):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 strip 获取 payload，供后续业务分支继续处理。
        payload = line[5:].strip()
        # 依据 self._pending_data 区分处理路径，保证 _consume_line 只执行适用分支
        if self._pending_data:
            # 调用 self._append_pending_data 完成 _consume_line 此阶段的边界操作
            self._append_pending_data(payload)
            # 在 _consume_line 此路径结束处理，避免落入后续不适用的操作
            return
        # [DONE] 为 OpenAI 风格流结束标记，不承载 usage
        if not payload or payload == "[DONE]":
            # Observing a marker neither invents usage nor substitutes for the transport's EOF.
            if payload == "[DONE]":
                # 保存 self._stream_done 的阶段状态，供 _consume_line 后续判断与输出复用
                self._stream_done = True
                # 依据 self.protocol 区分处理路径，保证 _consume_line 只执行适用分支
                if self.protocol == "openai_chat":
                    # 保存 self.has_completed_response 的阶段状态，供 _consume_line 后续判断与输出复用
                    self.has_completed_response = True
                # 调用 performance.mark 完成 _consume_line 此阶段的边界操作
                performance.mark("upstream.done")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 loads 获取 decoded，供后续业务分支继续处理。
            decoded = json.loads(payload)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except json.JSONDecodeError as exc:
            # Preserve immediate single-line provider compatibility, but an
            # unfinished JSON object may span multiple SSE data fields. Join it
            # once at the event boundary, rather than retrying on every line.
            if payload.startswith("{") and exc.pos >= len(payload):
                # 调用 self._append_pending_data 完成 _consume_line 此阶段的边界操作
                self._append_pending_data(payload)
            # 在 _consume_line 此路径结束处理，避免落入后续不适用的操作
            return
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (TypeError, ValueError):
            # 在 _consume_line 此路径结束处理，避免落入后续不适用的操作
            return
        # 调用 self._consume_decoded 完成 _consume_line 此阶段的边界操作
        self._consume_decoded(decoded)

    # 定义函数 _append_pending_data，接收 self, data
    def _append_pending_data(self, data: str) -> None:
        # 推进 self._pending_data_bytes 的累计状态，让后续判定包含本轮处理结果
        self._pending_data_bytes += len(data.encode("utf-8")) + 1
        # 依据 self._pending_data_bytes、self._max_event_bytes 区分处理路径，保证 _append_pending_data 只执行适用分支
        if self._pending_data_bytes > self._max_event_bytes:
            # 通过 self._pending_data.clear 维护 _append_pending_data 的阶段集合，使后续成员处理基于最新状态
            self._pending_data.clear()
            # 保存 self._pending_data_bytes 的阶段状态，供 _append_pending_data 后续判断与输出复用
            self._pending_data_bytes = 0
            # 终止 _append_pending_data 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("SSE event exceeds the upstream response budget")
        # 通过 self._pending_data.append 维护 _append_pending_data 的阶段集合，使后续成员处理基于最新状态
        self._pending_data.append(data)

    # 定义函数 _flush_pending_data，接收 self
    def _flush_pending_data(self) -> None:
        # 根据 self._pending_data 识别可提前完成的路径，避免继续执行后续步骤
        if not self._pending_data:
            # 在 _flush_pending_data 此路径结束处理，避免落入后续不适用的操作
            return
        # 经 Constant.join 取得 payload，供 _flush_pending_data 后续步骤使用
        payload = "\n".join(self._pending_data)
        # 通过 self._pending_data.clear 维护 _flush_pending_data 的阶段集合，使后续成员处理基于最新状态
        self._pending_data.clear()
        # 保存 self._pending_data_bytes 的阶段状态，供 _flush_pending_data 后续判断与输出复用
        self._pending_data_bytes = 0
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 恢复 decoded 的结构化输入，后续逻辑只处理解析后的数据形状
            decoded = json.loads(payload)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (TypeError, ValueError):
            # 在 _flush_pending_data 此路径结束处理，避免落入后续不适用的操作
            return
        # 调用 self._consume_decoded 完成 _flush_pending_data 此阶段的边界操作
        self._consume_decoded(decoded)

    # 定义函数 _consume_decoded，接收 self, decoded
    def _consume_decoded(self, decoded: Any) -> None:
        # 非对象 data 无法承载协议 usage，直接忽略但不影响后续帧。
        if not isinstance(decoded, dict):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # Inspect already-decoded data; never add JSON parsing or per-frame database writes.
        failed = upstream_payload_failed(decoded)
        self.has_upstream_error = self.has_upstream_error or failed
        # A trailing error still affects delivery but cannot replace terminal usage or tier.
        if self.has_completed_response:
            if failed:
                self._evidence_payload = decoded
            return
        # 依据 self.protocol、decoded.get 区分处理路径，保证 _consume_decoded 只执行适用分支
        if (
            self.protocol == "openai_responses"
            and decoded.get("type")
            in ("response.completed", "response.incomplete", "response.failed", "response.cancelled")
        ) or (self.protocol == "anthropic_messages" and decoded.get("type") == "message_stop"):
            # 保存 self.has_completed_response 的阶段状态，供 _consume_decoded 后续判断与输出复用
            self.has_completed_response = True
        # 调用 self.service_tier_observer.observe 完成 _consume_decoded 此阶段的边界操作
        self.service_tier_observer.observe(decoded, streaming=True)
        # 调用 performance.content_event 完成 _consume_decoded 此阶段的边界操作
        performance.content_event(decoded, self.protocol)

        # 复用共享边界 app.domains.accounting.cache_observation，避免在本模块复制其规则
        from app.domains.accounting.cache_observation import is_content_event

        # 依据 self.first_content_at、is_content_event、decoded、self.protocol 区分处理路径，保证 _consume_decoded 只执行适用分支
        if self.first_content_at is None and is_content_event(decoded, self.protocol):
            # 为 self.first_content_at 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            self.first_content_at = time.perf_counter()
        # The latest response frame remains diagnostic evidence; token aggregation is protocol-specific.
        self._evidence_payload = decoded
        # Anthropic reports usage across message_start and message_delta frames.
        if self.protocol == "anthropic_messages":
            # 根据 decoded.get('type') == 'message_start' 选择对应业务分支。
            if decoded.get("type") == "message_start":
                message = decoded.get("message")
                if (
                    self._payload is not None
                    or not isinstance(message, dict)
                    or not isinstance(message.get("usage"), dict)
                ):
                    self._invalid_usage = True
                    return
                self._payload = {"message": dict(message)}
            elif decoded.get("type") == "message_delta" and self._payload is not None:
                message = dict(self._payload["message"])
                usage = dict(message["usage"])
                counts = decoded.get("usage")
                if not isinstance(counts, dict):
                    self._invalid_usage = True
                    return
                # Anthropic message_delta reports cumulative output, including thinking tokens.
                if "output_tokens" in counts:
                    before, after = usage.get("output_tokens", 0), counts["output_tokens"]
                    if type(before) is not int or type(after) is not int or after < before:
                        self._invalid_usage = True
                    self._anthropic_output = True
                usage.update(counts)
                message["usage"] = usage
                self._payload["message"] = message
            return
        if self.protocol == "openai_responses":
            if self.has_completed_response:
                self._payload = decoded
            return
        if isinstance(decoded.get("usage"), dict) and decoded["usage"]:
            # 准备 self._payload，作为当前流程的中间状态或输出数据。
            self._payload = decoded


# 业务意图：基于请求体启发式估算 input/output tokens（准入预冻结用）.
def estimate_tokens(body: Mapping[str, Any]) -> TokenEstimate:
    """基于请求体启发式估算 input/output tokens（准入预冻结用）."""
    # 估算只接受映射，避免把字符串/列表当作请求对象继续路由。
    if not isinstance(body, Mapping):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayError("invalid_request_body", status_code=400)
    # 不同协议使用 messages/input/prompt，按优先级读取客户端实际输入。
    input_value = body.get("messages", body.get("input", body.get("prompt", "")))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # JSON 长度提供跨协议的稳定粗略估算；不可序列化值回退到字符串。
        encoded = json.dumps(input_value, ensure_ascii=False, separators=(",", ":"))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 调用 str 获取 encoded，供后续业务分支继续处理。
        encoded = str(input_value)
    # 调用 max 获取 input_tokens，供后续业务分支继续处理。
    input_tokens = max(1, min(10_000_000, (len(encoded) + 3) // 4))
    # 输出上限兼容三种常见字段，非法值回退为安全默认值。
    raw_output = body.get(
        "max_tokens",
        body.get("max_completion_tokens", body.get("max_output_tokens", 1024)),
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 int 获取 output_tokens，供后续业务分支继续处理。
        output_tokens = int(raw_output)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 准备 output_tokens，作为当前流程的中间状态或输出数据。
        output_tokens = 1024
    # 调用 max 获取 output_tokens，供后续业务分支继续处理。
    output_tokens = max(1, min(10_000_000, output_tokens))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return TokenEstimate(input_tokens=input_tokens, output_tokens=output_tokens)


# 业务意图：从非流式响应 JSON 提取 usage 字典。
def extract_usage(payload: Any, protocol: str) -> RawUsageSnapshot | None:
    """从非流式响应 JSON 提取 usage 字典。"""
    # 非对象响应（例如 provider 纯文本错误）没有可提取的 usage 证据。
    if not isinstance(payload, Mapping):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return extract_raw_usage(payload, protocol)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：将提取的 usage 规范为内部计数字段。
def normalize_usage(raw: RawUsageSnapshot) -> UsageNormalizationResult:
    """将提取的 usage 规范为内部计数字段。"""
    # 保持非流式和流式终态走同一归一化合约。
    return normalize_raw_usage(raw)


# 业务意图：Guarantee that model mapping and complete rates exist before network I/O.


# 业务意图：Protocol facade over the BE-05 durable gateway state machine.
def dispatch_budget(request: Any) -> int:
    """A frozen provider account may only be tried once per logical request."""
    context = request.admission_context
    if context is None:
        return 1
    routes = context.routing_candidate_snapshot
    if routes.get("response_continuation"):
        return 1
    accounts = {row.get("provider_account_id") for row in routes.get("candidates", ())}
    accounts.discard(None)
    maximum = int(context.max_billable_attempts)
    return min(len(accounts), maximum) if accounts else maximum


class GatewayOrchestrator:
    """
    Protocol facade over the BE-05 durable gateway state machine.

    网关编排器：非流式与开流入口。
    """

    # 业务意图：装配准入、状态机、上游、限流等依赖。
    def __init__(self, runtime: Mapping[str, Any]) -> None:
        """装配准入、状态机、上游、限流等依赖。"""
        # 准备 self.runtime，作为当前流程的中间状态或输出数据。
        self.runtime = runtime

    # 业务意图：释放用户限流租约。
    async def _release_user_limit(self, lease: Any) -> None:
        """释放用户限流租约。"""
        # 调用 get 获取 limiter，供后续业务分支继续处理。
        limiter = self.runtime.get("user_request_limiter")
        # 测试替身或旧运行时可能没有 limiter，释放动作保持可选。
        if limiter is not None:
            # 调用 release 完成当前阶段的外部交互或状态处理。
            await limiter.release(lease)

    # 业务意图：非流式主链路编排.
    async def handle_non_stream(
        self,
        *,
        raw_key: str,
        body: dict[str, Any],
        protocol: str,
        idempotency_key: str | None,
        client_ip: str | None,
    ) -> GatewayResponse:
        """
        非流式主链路编排.

        步骤：鉴权/准入(额度预冻结) → admit 落库 → 账户选择 prepare_attempt →
        上游 dispatch → 响应处理/校验 → 额度结算 account_usage；
        可重试错误在 max_billable_attempts 内切换 attempt。
        """
        # 调用 get 获取 admission_adapter，供后续业务分支继续处理。
        admission_adapter = self.runtime.get("gateway_admission")
        # 调用 get 获取 machine，供后续业务分支继续处理。
        machine = self.runtime.get("gateway_state_machine")
        # 缺少任一核心依赖时拒绝请求，避免部分链路绕过持久化状态机。
        if not callable(admission_adapter) or not isinstance(machine, GatewayStateMachine):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError("gateway_runtime_incomplete", status_code=503)
        # 准备 user_limit_lease，作为当前流程的中间状态或输出数据。
        user_limit_lease = None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 1) 鉴权 + 额度预冻结 + 路由/费率快照（admission 适配器）
            admission_value = await admission_adapter(
                raw_key=raw_key,
                body=dict(body),
                protocol=protocol,
                idempotency_key=idempotency_key,
                client_ip=client_ip,
                stream=False,
            )
            from app.domains.accounting.gateway_admission import GatewayAdmissionResult

            if not isinstance(admission_value, GatewayAdmissionResult):
                raise GatewayError("gateway_admission_contract_invalid", status_code=503)
            user_limit_lease = admission_value.user_limit_lease
            command = admission_value.command
            outbound_body = admission_value.outbound_body
            replay_request = admission_value.replay_request
            # 幂等重放优先使用已有 request，不能再次创建预冻结或上游 attempt。
            await request_audit.emit(stage="admission")
            # 根据 replay_request is not None 选择对应业务分支。
            if replay_request is not None:
                # 准备 (request, replayed)，作为当前流程的中间状态或输出数据。
                request, replayed = replay_request, True
            # 根据 command is not None 选择对应业务分支。
            elif command is not None:
                # 2) 准入落库（幂等）：创建 GatewayRequest 状态
                request, replayed = await machine.admit(command)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError("gateway_admission_contract_invalid", status_code=503)
            # 已完成请求若有响应快照直接返回；终态无快照则报告幂等状态。
            await request_audit.emit(
                request_id=request.request_id, replayed=replayed, gateway_status=request.status.value
            )
            # 根据 replayed 选择对应业务分支。
            if replayed and request.failure_code in {
                "quota_cycle_wait_timed_out",
                "quota_cycle_wait_cancelled",
                "quota_cycle_quote_changed",
            }:
                raise GatewayError(request.failure_code, status_code=409)
            if replayed:
                # 根据 request.response_snapshot is not None 选择对应业务分支。
                if request.response_snapshot is not None:
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return GatewayResponse(data=request.response_snapshot)
                # 准备 terminal，作为当前流程的中间状态或输出数据。
                terminal = {
                    RequestLifecycleStatus.ACCOUNTED,
                    RequestLifecycleStatus.RELEASED,
                    RequestLifecycleStatus.FAILED,
                }
                # 准备 code，作为当前流程的中间状态或输出数据。
                code = (
                    "idempotent_response_unavailable"
                    if request.status in terminal
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else "idempotent_request_in_progress"
                )
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError(code, status_code=409)
            # quota cycle closing 期间不进入账户选择，等待下一次请求/重试。
            if request.status is RequestLifecycleStatus.WAITING_QUOTA_CYCLE:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError("quota_cycle_closing", status_code=409)
            # 准备 max_attempts，作为当前流程的中间状态或输出数据。
            max_attempts = dispatch_budget(request)

            async def renew_user_limit() -> None:
                """保留长非流式请求的用户并发占用。"""
                # 无限流租约的内部调用不需要访问限流后端。
                limiter = self.runtime.get("user_request_limiter")
                # 依据 limiter、user_limit_lease 区分处理路径，保证 renew_user_limit 只执行适用分支
                if limiter is not None and user_limit_lease is not None:
                    # 等待 limiter.renew 完成 renew_user_limit 此阶段的边界操作
                    await limiter.renew(user_limit_lease)

            # 准备 result，作为当前流程的中间状态或输出数据。
            result = None
            # 3) 账户选择 + 上游转发 + 响应处理 + 额度结算（单 attempt 内完成；可重试则换号）
            # attempt 序号从持久化计数继续，确保恢复/重放不重复使用旧 attempt。
            for attempt_no in range(request.billable_attempt_count + 1, max_attempts + 1):
                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(stage="upstream")
                # 调用 dispatch_attempt 获取 result，供后续业务分支继续处理。
                try:
                    result = await machine.dispatch_attempt(
                        request,
                        attempt_no=attempt_no,
                        outbound_body=outbound_body,
                        protocol=protocol,
                        final_attempt=attempt_no == max_attempts,
                        renew_user_limit=renew_user_limit,
                    )
                except GatewayStateError as error:
                    # A capacity change before failover must not replace a real upstream rejection.
                    if (
                        error.code in RETRY_TARGET_UNAVAILABLE
                        and result is not None
                        and result.evidence is not None
                        and result.evidence.status_code is not None
                        and result.evidence.status_code >= 400
                    ):
                        break
                    raise
                request = result.request
                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(stage="settlement", gateway_status=request.status.value)

                # 仅当证据标记 retryable（如特定上游状态）且未超上限时继续下一账户
                # Log the existing retry decision, including exhaustion and success after a previous failed attempt.
                from app.core.request_logging import log_event

                # 保存 retryable 的阶段状态，供 handle_non_stream 后续判断与输出复用
                retryable = bool(
                    not result.replayed
                    and result.evidence is not None
                    and result.evidence.retryable
                    and result.evidence.normalization is None
                    and request.status is RequestLifecycleStatus.ADMITTED
                    and result.evidence.disposition
                    in {ConsumptionDisposition.CONFIRMED_NO_USAGE, ConsumptionDisposition.CANCELLED_NO_USAGE}
                )
                # 调用 log_event 完成 handle_non_stream 此阶段的边界操作
                log_event(
                    "upstream.retry_decision",
                    request_id=request.request_id,
                    attempt_no=attempt_no,
                    retryable=retryable,
                    will_retry=bool(retryable and attempt_no < max_attempts),
                    decision=(
                        "retry_scheduled"
                        if retryable and attempt_no < max_attempts
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else "retry_budget_exhausted"
                        if retryable
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else "attempt_terminal"
                    ),
                    reason=(result.evidence.error_code if result.evidence else "usage_unknown")
                    or ("upstream_http_retryable" if retryable else "attempt_terminal"),
                )
                # 依据 result.evidence、result.evidence.retryable 区分处理路径，保证 handle_non_stream 只执行适用分支
                if not retryable:
                    # 根据当前条件调整循环控制流。
                    break
            # 没有可执行 attempt 通常意味着状态机配置不完整。
            if result is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError("gateway_attempt_unavailable", status_code=503)
        # 状态机错误只向客户端暴露稳定 code/status，避免泄露数据库细节。
        except GatewayStateError as error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError(error.code, str(error), status_code=error.status_code) from None
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 无论 admission/dispatch/settle 如何退出，都必须释放用户租约。
            if user_limit_lease is not None:
                # 调用 _release_user_limit 完成当前阶段的外部交互或状态处理。
                await self._release_user_limit(user_limit_lease)
        # 上游明确返回 HTTP 错误时保留其 body/headers，避免包装成错误的成功 payload。
        if result.evidence is not None and (
            result.evidence.status_code is not None and not 200 <= result.evidence.status_code < 300
        ):
            raise UpstreamResponseError(
                result.evidence.status_code,
                result.evidence.raw_body or b"",
                dict(result.evidence.headers),
                enterprise_id=result.attempt.enterprise_id,
                provider_id=result.attempt.provider_id,
            )
        # 有上游 HTTP 错误时已透传；只有缺少可透传响应的用量不确定才生成本地错误。
        if result.evidence is not None and result.evidence.error_code == "upstream_protocol_error":
            payload = result.evidence.payload
            if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
                # Never expose output or metering data from a contradictory success envelope.
                body = {"error": payload["error"]}
                if protocol == "anthropic_messages":
                    body["type"] = "error"
                raise UpstreamResponseError(
                    result.evidence.status_code or 502,
                    json.dumps(body).encode(),
                    dict(result.evidence.headers),
                    enterprise_id=result.attempt.enterprise_id,
                    provider_id=result.attempt.provider_id,
                )
        if result.request.status is RequestLifecycleStatus.UNKNOWN_USAGE:
            raise GatewayError("upstream_usage_unknown", status_code=502)
        # 重试已经结束；未收到上游 HTTP 响应的明确失败也必须返回网关错误。
        if result.evidence is not None and result.evidence.error_code is not None:
            # 本地池饱和已经释放未消费预留；提示客户端稍后重试，不伪装成上游故障。
            temporary_unavailable = result.evidence.error_code in {"upstream_pool_busy", "account_cooling_down"}
            # 终止 handle_non_stream 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayError(
                result.evidence.error_code,
                status_code=503 if temporary_unavailable else 502,
                retry_after=1 if temporary_unavailable else None,
            )

        # 仅重复派发才读取已完成的响应快照。输出校验不撤销已确认的上游消费。
        if result.replayed:
            payload = result.request.response_snapshot
        elif result.evidence is not None:
            payload = result.evidence.payload
        else:
            raise GatewayError("gateway_attempt_unavailable", status_code=503)
        payload = await self._validate_output(
            authenticated=admission_value.authenticated,
            request_id=result.request.request_id,
            protocol=protocol,
            model=str(outbound_body.get("model") or ""),
            payload=payload,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return GatewayResponse(
            data=payload, enterprise_id=result.attempt.enterprise_id, provider_id=result.attempt.provider_id
        )

    # 业务意图：对非流式输出做内容策略校验。
    async def _validate_output(
        self,
        *,
        authenticated: Any,
        request_id: str,
        protocol: str,
        model: str,
        payload: Any,
    ) -> Any:
        """对非流式输出做内容策略校验。"""

        # 复用共享边界 app.domains.integrations.content_safety，避免在本模块复制其规则
        from app.domains.integrations.content_safety import (
            ContentSafetyRejectedError,
            record_output_validation_deferred,
            validate_content,
        )

        # 复用共享边界 app.domains.integrations.content_safety_coverage，避免在本模块复制其规则
        from app.domains.integrations.content_safety_coverage import output_validation_available

        # 依据 output_validation_available 区分处理路径，保证 _validate_output 只执行适用分支
        if not output_validation_available():
            # 等待 record_output_validation_deferred 完成 _validate_output 此阶段的边界操作
            await record_output_validation_deferred(
                enterprise_id=int(authenticated.key.enterprise_id),
                audit_context={
                    "user_id": int(authenticated.user.id),
                    "access_key_id": int(authenticated.key.id),
                    "request_id": request_id,
                    "protocol": protocol,
                    "model": model,
                },
            )
            # 将 payload 交还调用方，作为 _validate_output 的处理结果
            return payload

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self.runtime["session_factory"]() as session:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 输出策略在独立事务中记录审计并提交结果。
                value = await validate_content(
                    session,
                    enterprise_id=int(authenticated.key.enterprise_id),
                    user_id=int(authenticated.user.id),
                    access_key_id=int(authenticated.key.id),
                    request_id=request_id,
                    protocol=protocol,
                    model=model,
                    stage="output",
                    value=payload,
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await session.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return value
            # 策略拒绝仍提交审计记录，再向客户端返回 400。
            except ContentSafetyRejectedError as error:
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await session.commit()
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError(error.reason_code, status_code=400) from None

    async def open_stream(self, **kwargs: Any) -> Any:
        """打开生产流式通道。"""
        # 调用 get 获取 stream_adapter，供后续业务分支继续处理。
        stream_adapter = self.runtime.get("gateway_stream")
        # 流式适配器缺失时不能降级到非流式，否则会改变客户端协议语义。
        if not callable(stream_adapter):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError("gateway_stream_runtime_incomplete", status_code=503)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await stream_adapter(**kwargs)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "GatewayError",
    "GatewayOrchestrator",
    "GatewayResponse",
    "StreamUsageAccumulator",
    "TokenEstimate",
    "UpstreamResponseError",
    "estimate_tokens",
    "extract_usage",
    "normalize_usage",
]
