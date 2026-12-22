"""Byte readers release their generators in the owning task, including early exits."""

# Exercise async ownership against the real readers while stubbing only external I/O.
import asyncio

# 装配 AsyncIterator 依赖，使 test_http_iterator_cleanup 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_http_iterator_cleanup 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 partial 依赖，使 test_http_iterator_cleanup 使用标准接口完成其职责
from functools import partial

# 装配 SimpleNamespace 依赖，使 test_http_iterator_cleanup 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_http_iterator_cleanup 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_http_iterator_cleanup 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import management_api

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import UpstreamDispatchError

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import http_transport

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaCredentialHandle,
    QuotaTransportRequest,
    QuotaTransportResponse,
    QuotaTransportResponseTooLargeError,
    QuotaTransportUnavailableError,
)


class TrackedResponse:
    """Expose generator finalization separately from response-context cleanup."""

    def __init__(self, mode: str) -> None:
        """Configure an observable stream and its terminal behavior."""
        # Record cleanup order and ownership without relying on garbage collection.
        self.mode = mode
        # 为 __init__ 准备 self.events 场景数据
        self.events: list[str] = []
        # 为 __init__ 准备 self.ready 场景数据
        self.ready = asyncio.Event()
        # 为 __init__ 准备 self.owner 场景数据
        self.owner: asyncio.Task[object] | None = None
        # 为 __init__ 准备 self.status_code 场景数据
        self.status_code = 200
        # 为 __init__ 准备 self.headers 场景数据
        self.headers = {"content-type": "application/json"}

    async def aiter_bytes(self) -> AsyncIterator[bytes]:
        """Yield JSON bytes and record deterministic generator finalization."""
        # A partial response can be cancelled, fail, or exceed the exact two-byte limit.
        try:
            # 向调用方逐项交付 b'{'
            yield b"{"
            # 依据 self.mode 区分处理路径，保证 aiter_bytes 只执行适用分支
            if self.mode == "cancel":
                # 调用 self.ready.set 完成 aiter_bytes 此阶段的边界操作
                self.ready.set()
                # 等待 asyncio.Future 完成 aiter_bytes 此阶段的边界操作
                await asyncio.Future()
            # 用 self.mode 守住此处前置约束，不满足合法路径时立即拒绝继续
            if self.mode == "failure":
                # 终止 aiter_bytes 此条失败路径，将异常交给调用方决定后续处理
                raise httpx.ReadError("synthetic read failure")
            # 向调用方逐项交付 b'}'
            yield b"}"
            # 依据 self.mode 区分处理路径，保证 aiter_bytes 只执行适用分支
            if self.mode == "oversized":
                # 向调用方逐项交付 b'!'
                yield b"!"
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # This must happen exactly once, before the reader propagates its outcome.
            self.events.append("iterator")
            # 为 aiter_bytes 准备 self.owner 场景数据
            self.owner = asyncio.current_task()


@pytest.mark.asyncio
@pytest.mark.parametrize("reader", ["gateway", "models", "quota"])
@pytest.mark.parametrize("mode", ["complete", "oversized", "failure", "cancel"])
async def test_readers_close_iterators_in_owning_task(
    monkeypatch: pytest.MonkeyPatch,
    reader: str,
    mode: str,
) -> None:
    """Assert bytes, error types, cancellation, cleanup ordering and secret clearing."""
    # Use the same observable async generator across all three production readers.
    response = TrackedResponse(mode)
    # 为 readers_close_iterators_in_owning_task 准备 secret 场景数据
    secret = bytearray(b"synthetic-secret")
    # 依据 reader 区分处理路径，保证 test_readers_close_iterators_in_owning_task 只执行适用分支
    if reader == "gateway":
        # 为 readers_close_iterators_in_owning_task 准备 upstream 场景数据
        upstream = ProductionHttpUpstream(None, None, max_response_bytes=2)
        # Retain the production reader's coroutine and original error classification.
        read = partial(upstream._bounded_read, response)
        # 为 readers_close_iterators_in_owning_task 准备 (oversized_error, read_error) 场景数据
        oversized_error, read_error = UpstreamDispatchError, httpx.ReadError
    # 依据 reader 区分处理路径，保证 test_readers_close_iterators_in_owning_task 只执行适用分支
    elif reader == "models":
        # 为 readers_close_iterators_in_owning_task 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(management_api, "_MODEL_SYNC_MAX_RESPONSE_BYTES", 2)
        # Patch only the size boundary, not the production management reader.
        read = partial(management_api._read_bounded_model_response, response)
        # 为 readers_close_iterators_in_owning_task 准备 (oversized_error, read_error) 场景数据
        oversized_error, read_error = ValueError, httpx.ReadError
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # Stub only the network boundary; exercise the actual quota transport and its finally block.
        @asynccontextmanager
        async def response_context() -> AsyncIterator[TrackedResponse]:
            """Record when response ownership is released after iterator cleanup."""
            # Exit ordering must remain observable when the reader raises or is cancelled.
            try:
                # 向调用方逐项交付 response
                yield response
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 通过 response.events.append 维护 response_context 的阶段集合，使后续成员处理基于最新状态
                response.events.append("response")

        @asynccontextmanager
        async def client_context(**_kwargs: object) -> AsyncIterator[SimpleNamespace]:
            """Replace only the HTTP client's transport context."""
            # The real send method still owns this context and clears its secret afterward.
            try:
                # 向调用方逐项交付 SimpleNamespace(stream=lambda *_args, **_kwargs: response_context())
                yield SimpleNamespace(stream=lambda *_args, **_kwargs: response_context())
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 通过 response.events.append 维护 client_context 的阶段集合，使后续成员处理基于最新状态
                response.events.append("client")

        # No DNS, database or remote service participates in these lifecycle tests.
        transport = http_transport.HttpQuotaTransport(
            session_factory=lambda: None,
            key_provider=None,
            fingerprinter=None,
            operation_urls={"quota": "https://api.example.test/quota"},
        )
        # Respect the production validator's returned IP contract while isolating DNS.
        monkeypatch.setattr(transport, "_validate_destination", AsyncMock(return_value=("8.8.8.8",)))
        # 为 readers_close_iterators_in_owning_task 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(transport, "_resolve_secret", AsyncMock(return_value=secret))
        # 为 readers_close_iterators_in_owning_task 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(http_transport.httpx, "AsyncClient", client_context)
        # 为 readers_close_iterators_in_owning_task 准备 request 场景数据
        request = QuotaTransportRequest(
            operation="quota",
            method="GET",
            url="https://api.example.test/quota",
            account_id=1,
            external_account_id="acct",
            timeout_ms=1000,
            max_response_bytes=2,
            credential_handle=QuotaCredentialHandle("system", 2, "api_key", 1),
            header_templates={},
        )
        # The quota result is asserted below after all response/client cleanup has completed.
        read = partial(transport.send, request)
        # 为 readers_close_iterators_in_owning_task 准备 (oversized_error, read_error) 场景数据
        oversized_error, read_error = QuotaTransportResponseTooLargeError, QuotaTransportUnavailableError

    async def run_reader() -> bytes | QuotaTransportResponse:
        """Check cleanup synchronously with the production reader's outcome."""
        # Check immediately in the same task; event-loop teardown must not be needed to pass.
        try:
            # 将 read 交还调用方，作为 run_reader 的处理结果
            return await read()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 为 run_reader 准备 expected 场景数据
            expected = ["iterator", "response", "client"] if reader == "quota" else ["iterator"]
            # 核对 response.events、expected 满足 run_reader 的预期契约
            assert response.events == expected
            # 核对 response.owner、asyncio.current_task 满足 run_reader 的预期契约
            assert response.owner is asyncio.current_task()
            # 依据 reader 区分处理路径，保证 run_reader 只执行适用分支
            if reader == "quota":
                # 核对 secret、bytearray 满足 run_reader 的预期契约
                assert secret == bytearray()

    # Verify actual task cancellation, not a synthetic exception thrown by a mock.
    if mode == "cancel":
        # 为 readers_close_iterators_in_owning_task 准备 task 场景数据
        task = asyncio.create_task(run_reader())
        # 等待 asyncio.wait_for 完成 test_readers_close_iterators_in_owning_task 此阶段的边界操作
        await asyncio.wait_for(response.ready.wait(), timeout=2)
        # 调用 task.cancel 完成 test_readers_close_iterators_in_owning_task 此阶段的边界操作
        task.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 readers_close_iterators_in_owning_task 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await task
            await task
    # 依据 mode 区分处理路径，保证 test_readers_close_iterators_in_owning_task 只执行适用分支
    elif mode in {"oversized", "failure"}:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 readers_close_iterators_in_owning_task 通过
        with pytest.raises(oversized_error if mode == "oversized" else read_error):
            # 等待 run_reader 完成 test_readers_close_iterators_in_owning_task 此阶段的边界操作
            await run_reader()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # At the exact size boundary the complete response remains usable.
        result = await run_reader()
        # 核对 result.payload、isinstance、QuotaTransportResponse、reader 满足 readers_close_iterators_in_owning_task 的预期契约
        assert (result.payload if isinstance(result, QuotaTransportResponse) else result) == (
            {} if reader == "quota" else b"{}"
        )
