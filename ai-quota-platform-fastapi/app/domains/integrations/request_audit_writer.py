"""Bounded group commit; a queued event is acknowledged only after durable delivery."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 request_audit_writer 使用标准接口完成其职责
import asyncio

# 装配 deque 依赖，使 request_audit_writer 使用标准接口完成其职责
from collections import deque

# 装配 Awaitable, Callable 依赖，使 request_audit_writer 使用标准接口完成其职责
from collections.abc import Awaitable, Callable

# 装配 Context 依赖，使 request_audit_writer 使用标准接口完成其职责
from contextvars import Context

# 装配 deepcopy 依赖，使 request_audit_writer 使用标准接口完成其职责
from copy import deepcopy

# 装配 dataclass 依赖，使 request_audit_writer 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 request_audit_writer 使用标准接口完成其职责
import json

# 装配 Any 依赖，使 request_audit_writer 使用标准接口完成其职责
from typing import Any


@dataclass
class _Delivery:
    """Own the snapshot until its database transaction has finished."""

    # Count in-flight records as well as queued records against both admission bounds.
    snapshot: dict[str, Any]
    # 固定 acknowledged 的字段类型边界，供构造与后续校验保持一致
    acknowledged: asyncio.Future[None]
    # 固定 size 的字段类型边界，供构造与后续校验保持一致
    size: int


class AuditWriter:
    """Coalesce concurrent arrivals without a flush timer or an extra database pool."""

    def __init__(
        self,
        commit: Callable[[list[dict[str, Any]]], Awaitable[None]],
        *,
        batch_size: int = 32,
        max_pending: int = 64,
        max_bytes: int = 1024 * 1024,
    ) -> None:
        """Bind one event loop and fixed queue limits to the API worker lifespan."""
        # Invalid bounds must fail before an event can be accepted but never drained.
        if min(batch_size, max_pending, max_bytes) < 1:
            # 终止 __init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("audit writer bounds must be positive")
        # 保存 self._commit 的阶段状态，供 __init__ 后续判断与输出复用
        self._commit = commit
        # 保存 self._batch_size 的阶段状态，供 __init__ 后续判断与输出复用
        self._batch_size = batch_size
        # 保存 self._max_pending 的阶段状态，供 __init__ 后续判断与输出复用
        self._max_pending = max_pending
        # 保存 self._max_bytes 的阶段状态，供 __init__ 后续判断与输出复用
        self._max_bytes = max_bytes
        # 保存 self._pending 的阶段状态，供 __init__ 后续判断与输出复用
        self._pending = 0
        # 保存 self._bytes 的阶段状态，供 __init__ 后续判断与输出复用
        self._bytes = 0
        # 经 deque 取得 self._queue，供 __init__ 后续步骤使用
        self._queue: deque[_Delivery] = deque()
        # 保存 self._task 的阶段状态，供 __init__ 后续判断与输出复用
        self._task: asyncio.Task[None] | None = None
        # 保存 self._closed 的阶段状态，供 __init__ 后续判断与输出复用
        self._closed = False

    def submit(self, snapshot: dict[str, Any]) -> asyncio.Future[None] | None:
        """Return a commit receipt, or decline admission so the caller writes directly."""
        # The caller falls back to the original durable path on saturation; no event is dropped.
        if self._closed or self._pending >= self._max_pending:
            # 将 此分支约定的值 交还调用方，作为 submit 的处理结果
            return None
        # 经 len 取得 size，供 submit 后续步骤使用
        size = len(json.dumps(snapshot, ensure_ascii=False, allow_nan=False).encode("utf-8"))
        # 根据 self._max_bytes、self._bytes、size 识别可提前完成的路径，避免继续执行后续步骤
        if self._bytes + size > self._max_bytes:
            # 将 此分支约定的值 交还调用方，作为 submit 的处理结果
            return None
        # 经 asyncio.get_running_loop(…).create_future 取得 receipt，供 submit 后续步骤使用
        receipt: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        # 经 _Delivery 取得 delivery，供 submit 后续步骤使用
        delivery = _Delivery(deepcopy(snapshot), receipt, size)
        # 通过 self._queue.append 维护 submit 的阶段集合，使后续成员处理基于最新状态
        self._queue.append(delivery)
        # 推进 self._pending 的累计状态，让后续判定包含本轮处理结果
        self._pending += 1
        # 推进 self._bytes 的累计状态，让后续判定包含本轮处理结果
        self._bytes += size
        # One drain task collects arrivals on the next loop turn and while a commit is in flight.
        # Do not inherit the first caller's tenant, audit or trace context into another tenant's write.
        if self._task is None:
            # 经 asyncio.create_task 取得 self._task，供 submit 后续步骤使用
            self._task = asyncio.create_task(self._run(), name="request-audit-writer", context=Context())
        # 将 receipt 交还调用方，作为 submit 的处理结果
        return receipt

    def _finish(self, delivery: _Delivery, error: BaseException | None) -> None:
        """Release admission capacity exactly once after a transaction has ended."""
        # 推进 self._pending 的累计状态，让后续判定包含本轮处理结果
        self._pending -= 1
        # 推进 self._bytes 的累计状态，让后续判定包含本轮处理结果
        self._bytes -= delivery.size
        # A timed-out caller has spooled its stable event ID and no longer consumes this receipt.
        if not delivery.acknowledged.done():
            # 依据 error 区分处理路径，保证 _finish 只执行适用分支
            if error is None:
                # 调用 delivery.acknowledged.set_result 完成 _finish 此阶段的边界操作
                delivery.acknowledged.set_result(None)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 调用 delivery.acknowledged.set_exception 完成 _finish 此阶段的边界操作
                delivery.acknowledged.set_exception(error)

    async def _run(self) -> None:
        """Commit sequential bounded batches; isolate transaction errors from the next batch."""
        # 为 _run 固定 active 的成员与顺序，后续处理以此集合为边界
        active: list[_Delivery] = []
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐轮处理 self._queue，使 _run 按声明的范围推进
            while self._queue:
                # Cancelled queued deliveries need no SQL; in-flight cancellation never cancels peers.
                while self._queue and len(active) < self._batch_size:
                    # 经 self._queue.popleft 取得 delivery，供 _run 后续步骤使用
                    delivery = self._queue.popleft()
                    # 依据 delivery.acknowledged.cancelled 区分处理路径，保证 _run 只执行适用分支
                    if delivery.acknowledged.cancelled():
                        # 调用 self._finish 完成 _run 此阶段的边界操作
                        self._finish(delivery, None)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 通过 active.append 维护 _run 的阶段集合，使后续成员处理基于最新状态
                        active.append(delivery)
                # 依据 active 区分处理路径，保证 _run 只执行适用分支
                if not active:
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 保存 error 的阶段状态，供 _run 后续判断与输出复用
                error: Exception | None = None
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 等待 self._commit 完成 _run 此阶段的边界操作
                    await self._commit([delivery.snapshot for delivery in active])
                # 捕获此处列出的异常，按该分支的规则处理失败
                except Exception as caught:
                    # Each caller retains the original duplicate-check or fsynced-spool fallback.
                    error = caught
                # 逐轮处理 active，使 _run 按声明的范围推进
                for delivery in active:
                    # 调用 self._finish 完成 _run 此阶段的边界操作
                    self._finish(delivery, error)
                # 通过 active.clear 维护 _run 的阶段集合，使后续成员处理基于最新状态
                active.clear()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Unexpected task cancellation must wake accepted callers instead of stranding receipts.
            stopped = RuntimeError("audit writer stopped before acknowledgement")
            # 逐轮处理 active，使 _run 按声明的范围推进
            for delivery in active:
                # 调用 self._finish 完成 _run 此阶段的边界操作
                self._finish(delivery, stopped)
            # 逐轮处理 self._queue，使 _run 按声明的范围推进
            while self._queue:
                # 调用 self._finish 完成 _run 此阶段的边界操作
                self._finish(self._queue.popleft(), stopped)
            # 保存 self._task 的阶段状态，供 _run 后续判断与输出复用
            self._task = None

    async def close(self) -> None:
        """Drain accepted events before the owning application disposes its database engines."""
        # 保存 self._closed 的阶段状态，供 close 后续判断与输出复用
        self._closed = True
        # 保存 task 的阶段状态，供 close 后续判断与输出复用
        task = self._task
        # 依据 task 区分处理路径，保证 close 只执行适用分支
        if task is not None:
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.shield 完成 close 此阶段的边界操作
                await asyncio.shield(task)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except asyncio.CancelledError:
                # Each database batch has its own deadline, including when the lifespan is cancelled.
                await task
                # 终止 close 此条失败路径，将异常交给调用方决定后续处理
                raise
