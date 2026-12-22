"""额度运行时测试用确定性传输与 DNS 桩.

为单测提供可复现的 Host 解析与按序返回的 HTTP 传输响应，避免依赖真实网络。

本文件是 ``HostResolver`` / ``QuotaTransport``（生产为 ``HttpQuotaTransport``）
的内存桩；无真实 DNS/HTTP，地址与响应均由测试注入。
"""

# 模块说明：实现 fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 fakes 使用标准接口完成其职责
import asyncio

# 装配 Mapping, Sequence 依赖，使 fakes 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 UTC, datetime 依赖，使 fakes 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 fakes 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaTransportRequest,
    QuotaTransportResponse,
)


# 业务意图：静态主机名 -> IP 列表解析器.
class StaticHostResolver:
    """静态主机名 -> IP 列表解析器.

    测试中模拟 DNS，返回构造时注入的地址映射。

    模拟 ``HostResolver``；差异：无真实 DNS，未配置主机返回空元组。
    """

    # 业务意图：注入 hostname -> IP 序列映射.
    def __init__(self, addresses: Mapping[str, Sequence[str]]) -> None:
        """注入 hostname -> IP 序列映射."""
        # 准备 self._addresses，作为当前流程的中间状态或输出数据。
        self._addresses = {key: tuple(value) for key, value in addresses.items()}

    # 业务意图：解析主机名；未配置时返回空元组.
    async def resolve(self, hostname: str) -> tuple[str, ...]:
        """解析主机名；未配置时返回空元组.

        Args:
            hostname: 目标主机名。

        Returns:
            预置 IP 字符串元组；无映射则为空。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._addresses.get(hostname, ())


# 业务意图：按序消费预置响应的额度传输桩.
class FakeQuotaTransport:
    """按序消费预置响应的额度传输桩.

    支持 ``started``/``gate`` 事件，便于并发与 in-flight 去重类测试。

    模拟 ``QuotaTransport`` / ``HttpQuotaTransport``；
    差异：无网络，按序弹出预置响应，耗尽则 RuntimeError。
    """

    # 业务意图：注入按序响应队列与可选同步事件.
    def __init__(
        self,
        responses: Sequence[QuotaTransportResponse],
        *,
        started: asyncio.Event | None = None,
        gate: asyncio.Event | None = None,
    ) -> None:
        """注入按序响应队列与可选同步事件."""
        # 调用 list 获取 self._responses，供后续业务分支继续处理。
        self._responses = list(responses)
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls: list[QuotaTransportRequest] = []
        # 准备 self._started，作为当前流程的中间状态或输出数据。
        self._started = started
        # 准备 self._gate，作为当前流程的中间状态或输出数据。
        self._gate = gate

    # 业务意图：记录请求并返回下一个预置响应.
    async def send(self, request: QuotaTransportRequest) -> QuotaTransportResponse:
        """记录请求并返回下一个预置响应.

        Args:
            request: 额度传输请求。

        Returns:
            队列头部的预置响应。

        Raises:
            RuntimeError: 预置响应已耗尽。
        """
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.calls.append(request)
        # 根据 self._started is not None 选择对应业务分支。
        if self._started is not None:
            # 调用 set 完成当前阶段的外部交互或状态处理。
            self._started.set()
        # 根据 self._gate is not None 选择对应业务分支。
        if self._gate is not None:
            # 测试可在 send 中途挂起，模拟慢上游
            await self._gate.wait()
        # 根据 not self._responses 选择对应业务分支。
        if not self._responses:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("fake quota transport is exhausted")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._responses.pop(0)


# 业务意图：构造单条测试用传输响应.
def fake_quota_response(
    payload: Mapping[str, Any] | None,
    *,
    observed_at: datetime | None = None,
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
) -> QuotaTransportResponse:
    """构造单条测试用传输响应.

    Args:
        payload: JSON 对象载荷，允许为 None。
        observed_at: 观测时间；默认当前 UTC。
        status_code: HTTP 状态码。
        headers: 响应头。

    Returns:
        不可变的 ``QuotaTransportResponse``。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaTransportResponse(
        status_code=status_code,
        payload=payload,
        headers=headers or {},
        observed_at=observed_at or datetime.now(UTC),
        body_size_bytes=0,
    )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["FakeQuotaTransport", "StaticHostResolver", "fake_quota_response"]
