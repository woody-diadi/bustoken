"""CR-03: preserve transport failures through retries and the public HTTP API."""

# 真实接口、编排器、状态机和 HTTP 适配器协作；只隔离准入、存储和网络。
from __future__ import annotations

# 装配 Callable 依赖，使 test_gateway_transport_failures 使用标准接口完成其职责
from collections.abc import Callable

# 装配 replace 依赖，使 test_gateway_transport_failures 使用标准接口完成其职责
from dataclasses import replace

# 装配 socket 依赖，使 test_gateway_transport_failures 使用标准接口完成其职责
import socket

# 装配 SimpleNamespace 依赖，使 test_gateway_transport_failures 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_gateway_transport_failures 使用标准接口完成其职责
from typing import Any, cast

# 装配 AsyncMock 依赖，使 test_gateway_transport_failures 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_gateway_transport_failures 使用标准接口完成其职责
import pytest

# API 客户端的错误体必须与入口生成的追踪头一致。
from app.core.capacity import CapacityFastAPI
from app.core.middleware import TraceMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import AccountingScope, ScopeSnapshot

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayOrchestrator

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import GatewayAdmissionResult

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AdmissionCommand,
    AdmissionContext,
    ConsumptionDisposition,
    GatewayStateError,
    GatewayStateMachine,
    RequestLifecycleStatus,
    UpstreamDispatchError,
)

# 流式测试同样经过生产开流适配器，避免仅替换路由异常掩盖透传缺失。
from app.domains.accounting.gateway_streaming import ProductionGatewayStreamAdapter

# 复用真实实现 test.unit.test_be08_gateway_adapters，避免在本模块复制其规则
from test.unit.test_be08_gateway_adapters import upstream_with_transport

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import _admission


# 三个兼容入口共享错误透传契约，普通请求和流式开流失败都必须携带追踪编号。
_PROTOCOLS = ("openai_chat", "openai_responses", "anthropic_messages")


async def _invoke_api(
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    protocol: str,
    max_attempts: int,
    # 相同的真实 HTTP 适配器分别经过普通派发与开流路径。
    stream: bool = False,
    mapper_factory: Callable[..., proxy_api.ResponseErrorMapper] | None = None,
) -> tuple[httpx.Response, FakeGatewayLifecycle, SimpleNamespace]:
    """通过内存 ASGI 调用真实路由，返回响应及可观察的计费/限流端口。"""
    # 此夹具只验证运输层；隔离配置库且保留真实派发传来的供应商身份。
    monkeypatch.setattr(
        proxy_api, "load_mapper", AsyncMock(side_effect=mapper_factory or proxy_api.ResponseErrorMapper)
    )
    # 使用协议合法的请求，避免在鉴权或参数校验阶段就提前退出。
    body: dict[str, Any] = {"model": "gpt-5", "stream": stream}
    # 为 _invoke_api 准备 headers 场景数据
    headers = {"Authorization": "Bearer test-key", "Idempotency-Key": "transport-failure"}
    # 依据 protocol 区分处理路径，保证 _invoke_api 只执行适用分支
    if protocol == "openai_responses":
        # 为 _invoke_api 准备 path 场景数据
        path = "/v1/responses"
        # 为 _invoke_api 准备 body['input'] 场景数据
        body["input"] = "hello"
    # 依据 protocol 区分处理路径，保证 _invoke_api 只执行适用分支
    elif protocol == "anthropic_messages":
        # 为 _invoke_api 准备 path 场景数据
        path = "/v1/messages"
        # 通过 body.update 维护 _invoke_api 的阶段集合，使后续成员处理基于最新状态
        body.update(messages=[{"role": "user", "content": "hello"}], max_tokens=10)
        # 通过 headers.update 维护 _invoke_api 的阶段集合，使后续成员处理基于最新状态
        headers.update({"x-api-key": "test-key", "anthropic-version": "2023-06-01"})
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 _invoke_api 准备 path 场景数据
        path = "/v1/chat/completions"
        # 为 _invoke_api 准备 body['messages'] 场景数据
        body["messages"] = [{"role": "user", "content": "hello"}]

    # 冻结真实准入上下文，重试上限由生产编排器读取而不是由测试手工循环。
    scope = ScopeSnapshot(AccountingScope.DEPARTMENT, 9, 3, 11, department_id=3)
    # 为 _invoke_api 准备 context 场景数据
    context = AdmissionContext(
        user_id=9,
        user_primary_department_id=3,
        accounting_scope=AccountingScope.DEPARTMENT,
        department_id=3,
        project_id=None,
        project_department_allocation_id=None,
        scope_snapshot=scope,
        quota_account_id=1,
        routing_policy_id=1,
        routing_policy_version=1,
        # 固定候选属于隔离端口夹具，快照结构仍通过真实准入契约校验。
        routing_candidate_snapshot={
            "candidates": [{"provider_account_id": account} for account in range(1, max_attempts + 1)],
            "candidate_checksum": "a" * 64,
        },
        max_billable_attempts=max_attempts,
    )
    # 为 _invoke_api 准备 base 场景数据
    base = cast(AdmissionCommand, _admission(body=body))
    # 准入快照与实际请求模式一致，供生产适配器决定普通派发或开流。
    command = replace(
        base, identity=replace(base.identity, client_type=protocol), protocol=protocol, context=context, stream=stream
    )
    # 为 _invoke_api 准备 admission 场景数据
    admission = GatewayAdmissionResult(
        command=command,
        outbound_body=body,
        authenticated=SimpleNamespace(key=SimpleNamespace(enterprise_id=1, id=11), user=SimpleNamespace(id=9)),
        user_limit_lease="user-lease",
    )

    # HTTP 错误分类保持生产实现，MockTransport 确保不会访问外部供应商。
    lifecycle = FakeGatewayLifecycle()
    # 为 _invoke_api 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream_with_transport(monkeypatch, handler))
    # 为 _invoke_api 准备 limiter 场景数据
    limiter = SimpleNamespace(release=AsyncMock(), renew=AsyncMock())
    # 开流错误发生在输出审核之前，数据库会话工厂不应被调用。
    admit = AsyncMock(return_value=admission)
    # 为 _invoke_api 准备 stream_adapter 场景数据
    stream_adapter = ProductionGatewayStreamAdapter(
        session_factory=cast(Any, None), admission=admit, machine=machine, user_request_limiter=limiter
    )
    # 为 _invoke_api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(
        proxy_api,
        "build_runtime",
        AsyncMock(
            return_value={
                "gateway_state_machine": machine,
                "gateway_admission": admit,
                # 使用真实生产开流失败处理，与非流式返回共用同一代理出口。
                "gateway_stream": stream_adapter,
                "user_request_limiter": limiter,
            }
        ),
    )
    # 内容审核不属于此回归；保留原始成功正文，只隔离该外部业务依赖。
    monkeypatch.setattr(
        GatewayOrchestrator,
        "_validate_output",
        AsyncMock(side_effect=lambda **kwargs: kwargs["payload"]),
    )
    # 为 _invoke_api 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 _invoke_api 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 入口中间件为所有客户端生成 trace_id，成功正文保持原状。
    if not isinstance(app, CapacityFastAPI):
        app.add_middleware(TraceMiddleware)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://gateway.test") as client:
        # 保留 response 的实际执行结果，供 _invoke_api 核对行为
        response = await client.post(path, json=body, headers=headers)
    # 失败响应必须独立于 SDK 或 User-Agent 携带同一请求的追踪编号。
    assert response.headers["x-trace-id"]
    # 依据 response.is_error 区分处理路径，保证 _invoke_api 只执行适用分支
    if response.is_error:
        # 核对 response.headers、response.json 满足 _invoke_api 的预期契约
        assert response.json()["trace_id"] == response.headers["x-trace-id"]
    # 将 response、lifecycle、limiter 交还调用方，作为 _invoke_api 的处理结果
    return response, lifecycle, limiter


def _assert_no_usage_released(lifecycle: FakeGatewayLifecycle, attempts: int) -> None:
    """确认每次失败都释放自己的预留，且没有生成用量或入账事件。"""
    # HTTP 变成失败不能改变已确认未消费的事实，也不能增加派发次数。
    request = next(iter(lifecycle.requests.values()))
    # 核对 request.status、RequestLifecycleStatus.RELEASED 满足 _assert_no_usage_released 的预期契约
    assert request.status is RequestLifecycleStatus.RELEASED
    # 核对 request.accumulated_quota_eq 满足 _assert_no_usage_released 的预期契约
    assert request.accumulated_quota_eq == 0
    # 核对 attempts、len、lifecycle.attempts 满足 _assert_no_usage_released 的预期契约
    assert len(lifecycle.attempts) == attempts
    # 核对 lifecycle.usage_amounts 满足 _assert_no_usage_released 的预期契约
    assert not lifecycle.usage_amounts
    # 核对 lifecycle.outbox 满足 _assert_no_usage_released 的预期契约
    assert not lifecycle.outbox
    # 逐轮处理 range、attempts，使 _assert_no_usage_released 按声明的范围推进
    for attempt_no in range(1, attempts + 1):
        # 逐轮处理 此处限定的输入，使 _assert_no_usage_released 按声明的范围推进
        for resource in ("provider_cap", "window", "quota", "lease"):
            # 核对 lifecycle.events.count、resource、request.request_id、attempt_no 满足 _assert_no_usage_released 的预期契约
            assert lifecycle.events.count(f"release:{resource}:{request.request_id}:{attempt_no}") == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("protocol", _PROTOCOLS)
@pytest.mark.parametrize("max_attempts", [1, 3])
@pytest.mark.parametrize("failure", ["connection_refused", "dns_failure", "connect_timeout"])
async def test_transport_failure_returns_502_after_all_attempts(
    monkeypatch: pytest.MonkeyPatch, protocol: str, max_attempts: int, failure: str
) -> None:
    """明确未消费的传输失败必须返回协议错误，而不是 200 null。"""
    # 在传输边界注入原始连接异常，让真实适配器决定错误码及可重试性。
    calls = 0

    def unavailable(request: httpx.Request) -> httpx.Response:
        """区分拒绝连接、DNS 和建连超时，均不打开真实连接。"""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
        if failure == "connect_timeout":
            # 终止 unavailable 此条失败路径，将异常交给调用方决定后续处理
            raise httpx.ConnectTimeout("connect timed out", request=request)
        # 为 unavailable 准备 cause 场景数据
        cause = (
            socket.gaierror(socket.EAI_NONAME, "name not found")
            if failure == "dns_failure"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else ConnectionRefusedError("connection refused")
        )
        # 终止 unavailable 此条失败路径，将异常交给调用方决定后续处理
        raise httpx.ConnectError("connection unavailable", request=request) from cause

    # 保留 (response, lifecycle, limiter) 的实际执行结果，供 transport_failure_returns_502_after_all_attempts 核对行为
    response, lifecycle, limiter = await _invoke_api(
        monkeypatch, unavailable, protocol=protocol, max_attempts=max_attempts
    )

    # 一直失败必须用尽允许的尝试，返回稳定错误码并保留各协议的错误结构。
    assert calls == max_attempts
    # 核对 response.status_code 满足 transport_failure_returns_502_after_all_attempts 的预期契约
    assert response.status_code == 502
    # 为 transport_failure_returns_502_after_all_attempts 准备 error 场景数据
    error = response.json()
    # 核对 error 满足 transport_failure_returns_502_after_all_attempts 的预期契约
    assert error["error"]["code"] == "upstream_connect_failed"
    # 核对 error、protocol 满足 transport_failure_returns_502_after_all_attempts 的预期契约
    assert error["error"]["type"] == ("api_error" if protocol == "anthropic_messages" else "gateway_error")
    # 依据 protocol 区分处理路径，保证 test_transport_failure_returns_502_after_all_attempts 只执行适用分支
    if protocol == "anthropic_messages":
        # 核对 error 满足 transport_failure_returns_502_after_all_attempts 的预期契约
        assert error["type"] == "error"
    # 核对 response.headers 满足 transport_failure_returns_502_after_all_attempts 的预期契约
    assert response.headers["x-bustoken-accounting-version"] == "1"
    # 调用 _assert_no_usage_released 完成 test_transport_failure_returns_502_after_all_attempts 此阶段的边界操作
    _assert_no_usage_released(lifecycle, max_attempts)
    # 核对 transport_failure_returns_502_after_all_attempts 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once_with("user-lease")


@pytest.mark.asyncio
@pytest.mark.parametrize("protocol", _PROTOCOLS)
async def test_retry_success_returns_body_and_charges_only_successful_attempt(
    monkeypatch: pytest.MonkeyPatch, protocol: str
) -> None:
    """首轮连接失败不能污染后续成功响应，也不能产生重复扣费。"""
    # 各协议的用量字段均使用真实归一化路径可识别的数据。
    usage = (
        {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}
        if protocol == "openai_chat"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"input_tokens": 10, "output_tokens": 2, "total_tokens": 12}
    )
    # 为 retry_success_returns_body_and_charges_only_successful_attempt 准备 payload 场景数据
    payload = {"id": "retry-success", "model": "provider-model", "usage": usage}
    # 为 retry_success_returns_body_and_charges_only_successful_attempt 准备 calls 场景数据
    calls = 0

    def fail_then_succeed(request: httpx.Request) -> httpx.Response:
        """第一次连接失败，第二次返回包含用量的成功响应。"""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 用 calls 守住此处前置约束，不满足合法路径时立即拒绝继续
        if calls == 1:
            # 终止 fail_then_succeed 此条失败路径，将异常交给调用方决定后续处理
            raise httpx.ConnectError("offline", request=request)
        # 将 httpx.Response、payload 交还调用方，作为 fail_then_succeed 的处理结果
        return httpx.Response(200, json=payload)

    # 保留 (response, lifecycle, limiter) 的实际执行结果，供 retry_success_returns_body_and_charges_only_successful_attempt 核对行为
    response, lifecycle, limiter = await _invoke_api(monkeypatch, fail_then_succeed, protocol=protocol, max_attempts=2)

    # 只结算第二次派发，第一次预留必须释放一次，客户端拿到完整成功正文。
    assert response.status_code == 200
    # 核对 payload、response.json 满足 retry_success_returns_body_and_charges_only_successful_attempt 的预期契约
    assert response.json() == payload
    # 核对 calls 满足 retry_success_returns_body_and_charges_only_successful_attempt 的预期契约
    assert calls == 2
    # 为 retry_success_returns_body_and_charges_only_successful_attempt 准备 request 场景数据
    request = next(iter(lifecycle.requests.values()))
    # 核对 request.status、RequestLifecycleStatus.ACCOUNTED 满足 retry_success_returns_body_and_charges_only_successful_atte…
    assert request.status is RequestLifecycleStatus.ACCOUNTED
    # 核对 set、lifecycle.usage_amounts、request.request_id 满足 retry_success_returns_body_and_charges_only_successful_attem…
    assert set(lifecycle.usage_amounts) == {(request.request_id, 2)}
    # 核对 request.accumulated_quota_eq、lifecycle.usage_amounts、request.req… 满足 retry_success_returns_body_and_charges_on…
    assert request.accumulated_quota_eq == lifecycle.usage_amounts[(request.request_id, 2)] > 0
    # 核对 len、lifecycle.outbox 满足 retry_success_returns_body_and_charges_only_successful_attempt 的预期契约
    assert len(lifecycle.outbox) == 1
    # 逐轮处理 此处限定的输入，使 test_retry_success_returns_body_and_charges_only_successful_attempt 按声明的范围推进
    for resource in ("provider_cap", "window", "quota", "lease"):
        # 核对 lifecycle.events.count、resource、request.request_id 满足 retry_success_returns_body_and_charges_only_successf…
        assert lifecycle.events.count(f"release:{resource}:{request.request_id}:1") == 1
    # 核对 retry_success_returns_body_and_charges_only_successful_attempt 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once_with("user-lease")


@pytest.mark.asyncio
@pytest.mark.parametrize("protocol", _PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("status", [400, 401, 403, 408, 422, 429, 500, 503])
@pytest.mark.parametrize("body_format", ["json", "text"])
async def test_upstream_http_error_keeps_status_body_and_retry_metadata(
    monkeypatch: pytest.MonkeyPatch, protocol: str, stream: bool, status: int, body_format: str
) -> None:
    """所有协议和请求模式保留上游错误，内部消费处置不会覆盖供应商信息。"""
    # 自定义错误字段和中文详情用于检验保留完整 JSON，文本错误也必须保留原文。
    payload = {
        "error": {"message": "供应商返回错误详情", "type": "provider_error", "code": "provider_code", "param": "model"},
        "request_id": "provider-request",
        "provider_extension": {"detail": [1, 2]},
    }
    # 为 upstream_http_error_keeps_status_body_and_retry_metadata 准备 original_text 场景数据
    original_text = "upstream unavailable: 供应商维护中"
    # 为 upstream_http_error_keeps_status_body_and_retry_metadata 准备 calls 场景数据
    calls = 0

    def rejected(_request: httpx.Request) -> httpx.Response:
        """从实际 HTTP 适配器开始返回不同状态和格式的错误。"""
        # 多次重试使用同一失败条件，最后一次详情须透传到客户端。
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 为 rejected 准备 headers 场景数据
        headers = {"retry-after": "7", "set-cookie": "private=1"}
        # 根据 body_format 识别可提前完成的路径，避免继续执行后续步骤
        if body_format == "json":
            # 将 httpx.Response、status、payload、headers 交还调用方，作为 rejected 的处理结果
            return httpx.Response(status, json=payload, headers=headers)
        # 将 httpx.Response、status、original_text、headers 交还调用方，作为 rejected 的处理结果
        return httpx.Response(status, text=original_text, headers=headers)

    # 生产编排器自己决定是否重试；所有客户端使用相同的路由和错误出口。
    response, lifecycle, limiter = await _invoke_api(
        monkeypatch, rejected, protocol=protocol, max_attempts=2, stream=stream
    )
    # 核对 response.status_code、status 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
    assert response.status_code == status
    # 为 upstream_http_error_keeps_status_body_and_retry_metadata 准备 content 场景数据
    content = response.json()
    # 核对 content.pop、response.headers 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
    assert content.pop("trace_id") == response.headers["x-trace-id"]
    # 依据 body_format 区分处理路径，保证 test_upstream_http_error_keeps_status_body_and_retry_metadata 只执行适用分支
    if body_format == "json":
        # 核对 content、payload 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
        assert content == payload
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 original_text、content 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
        assert content["error"]["message"] == original_text
    # 核对 response.headers 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
    assert response.headers["retry-after"] == "7"
    # 核对 response.headers 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
    assert "set-cookie" not in response.headers
    # 返回上游错误不代表确认未消费；408/5xx 仍保留待恢复责任且不凭空入账。
    # A timeout or 5xx may already have incurred a charge in either transport.
    attempts = 2 if status == 429 else 1
    # 核对 calls、attempts 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
    assert calls == attempts
    # 依据 status 区分处理路径，保证 test_upstream_http_error_keeps_status_body_and_retry_metadata 只执行适用分支
    if status == 408 or status >= 500:
        # 核对 next(…).status、RequestLifecycleStatus.UNKNOWN_USAGE、next、iter、li… 满足 upstream_http_error_keeps_status_body…
        assert next(iter(lifecycle.requests.values())).status is RequestLifecycleStatus.UNKNOWN_USAGE
        # 核对 lifecycle.usage_amounts、lifecycle.outbox 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
        assert not lifecycle.usage_amounts and not lifecycle.outbox
        # 核对 any、event.startswith、lifecycle.events 满足 upstream_http_error_keeps_status_body_and_retry_metadata 的预期契约
        assert not any(event.startswith("release:quota:") for event in lifecycle.events)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 _assert_no_usage_released 完成 test_upstream_http_error_keeps_status_body_and_retry_metadata 此阶段的边界操作
        _assert_no_usage_released(lifecycle, attempts)
    # 核对 upstream_http_error_keeps_status_body_and_retry_metadata 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once_with("user-lease")


@pytest.mark.asyncio
@pytest.mark.parametrize("protocol", _PROTOCOLS)
async def test_lost_response_retains_unknown_liability_without_retry(
    monkeypatch: pytest.MonkeyPatch, protocol: str
) -> None:
    """可能已消费的响应丢失不能当成连接失败释放额度或继续重试。"""
    # 给出三次尝试机会，但读超时没有确认未消费的证据，因此只能派发一次。
    calls = 0

    def response_lost(request: httpx.Request) -> httpx.Response:
        """模拟请求已经可能送达、读取响应时发生超时。"""
        # 复用并允许修改外层函数的状态 calls
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 终止 response_lost 此条失败路径，将异常交给调用方决定后续处理
        raise httpx.ReadTimeout("response lost", request=request)

    # 保留 (response, lifecycle, limiter) 的实际执行结果，供 lost_response_retains_unknown_liability_without_retry 核对行为
    response, lifecycle, limiter = await _invoke_api(monkeypatch, response_lost, protocol=protocol, max_attempts=3)
    # 保留 unknown 路径和额度责任，不能用新的错误字段把它转成未消费。
    assert calls == 1
    # 核对 response.status_code 满足 lost_response_retains_unknown_liability_without_retry 的预期契约
    assert response.status_code == 502
    # 核对 response.json 满足 lost_response_retains_unknown_liability_without_retry 的预期契约
    assert response.json()["error"]["code"] == "upstream_usage_unknown"
    # 核对 next(…).status、RequestLifecycleStatus.UNKNOWN_USAGE、next、iter、li… 满足 lost_response_retains_unknown_liability_w…
    assert next(iter(lifecycle.requests.values())).status is RequestLifecycleStatus.UNKNOWN_USAGE
    # 核对 lifecycle.usage_amounts 满足 lost_response_retains_unknown_liability_without_retry 的预期契约
    assert not lifecycle.usage_amounts
    # 核对 any、event.startswith、lifecycle.events 满足 lost_response_retains_unknown_liability_without_retry 的预期契约
    assert not any(event.startswith("release:quota:") for event in lifecycle.events)
    # 核对 lost_response_retains_unknown_liability_without_retry 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once_with("user-lease")


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("retryable", [False, True])
async def test_dispatch_failure_keeps_code_and_consumption_evidence(stream: bool, retryable: bool) -> None:
    """两种派发入口都保留原始失败码，同时保留消费处置和重试标志。"""
    # 使用非连接类的既有错误码，证明映射依据显式失败信息而非硬编码一种网络错误。
    lifecycle, upstream = FakeGatewayLifecycle(), FakeUpstream()
    # 为 dispatch_failure_keeps_code_and_consumption_evidence 准备 error 场景数据
    error = UpstreamDispatchError(
        "attempt_binding_unavailable", disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE, retryable=retryable
    )
    # 保留 upstream.dispatch_result 的实际执行结果，供 dispatch_failure_keeps_code_and_consumption_evidence 核对行为
    upstream.dispatch_result = error
    # 为 dispatch_failure_keeps_code_and_consumption_evidence 准备 machine 场景数据
    machine = GatewayStateMachine(lifecycle, upstream)
    # 为 dispatch_failure_keeps_code_and_consumption_evidence 准备 (request, _) 场景数据
    request, _ = await machine.admit(_admission())
    # 依据 stream 区分处理路径，保证 test_dispatch_failure_keeps_code_and_consumption_evidence 只执行适用分支
    if stream:
        # 为 dispatch_failure_keeps_code_and_consumption_evidence 准备 (attempt, _, _) 场景数据
        attempt, _, _ = await machine.prepare_stream_attempt(
            request, attempt_no=1, outbound_body={}, protocol="openai_chat"
        )
        # 保留 result 的实际执行结果，供 dispatch_failure_keeps_code_and_consumption_evidence 核对行为
        result = await machine.fail_stream_attempt(request, attempt, error, final_attempt=True)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保留 result 的实际执行结果，供 dispatch_failure_keeps_code_and_consumption_evidence 核对行为
        result = await machine.dispatch_attempt(
            request, attempt_no=1, outbound_body={}, protocol="openai_chat", final_attempt=True
        )

    # 没有 HTTP 响应时错误码仍需存在，才能让调用方拒绝默认成功返回。
    assert result.evidence is not None
    # 核对 result.evidence.error_code、error.code 满足 dispatch_failure_keeps_code_and_consumption_evidence 的预期契约
    assert result.evidence.error_code == error.code
    # 核对 result.evidence.status_code 满足 dispatch_failure_keeps_code_and_consumption_evidence 的预期契约
    assert result.evidence.status_code is None
    # 核对 result.evidence.disposition、ConsumptionDisposition.CONFIRMED_NO_… 满足 dispatch_failure_keeps_code_and_consumpti…
    assert result.evidence.disposition is ConsumptionDisposition.CONFIRMED_NO_USAGE
    # 核对 result.evidence.retryable、retryable 满足 dispatch_failure_keeps_code_and_consumption_evidence 的预期契约
    assert result.evidence.retryable is retryable
    # 调用 _assert_no_usage_released 完成 test_dispatch_failure_keeps_code_and_consumption_evidence 此阶段的边界操作
    _assert_no_usage_released(lifecycle, 1)


@pytest.mark.parametrize("protocol", _PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
async def test_mapping_uses_the_final_provider_after_retry(
    monkeypatch: pytest.MonkeyPatch,
    protocol: str,
    stream: bool,
) -> None:
    """A retry that selects another provider must load that provider's message rules."""

    # 复用真实实现 app.domains.supply.error_mapping，避免在本模块复制其规则
    from app.domains.supply.error_mapping import MessageRule, ResponseErrorMapper

    # Change only the fake lifecycle's selected identity; keep real orchestration, retry and HTTP errors.
    prepare = FakeGatewayLifecycle.prepare_attempt

    async def choose_provider(self: FakeGatewayLifecycle, command: Any) -> Any:
        """Give consecutive attempts distinct trusted provider identities."""
        # Both lifecycle storage and the returned attempt must agree on the provider actually dispatched.
        attempt, replayed = await prepare(self, command)
        # 为 choose_provider 准备 attempt 场景数据
        attempt = replace(attempt, provider_id=command.attempt_no * 11)
        # 为 choose_provider 准备 self.attempts[attempt.request_id, attempt.attempt_no] 场景数据
        self.attempts[(attempt.request_id, attempt.attempt_no)] = attempt
        # 将 attempt、replayed 交还调用方，作为 choose_provider 的处理结果
        return attempt, replayed

    # 为 mapping_uses_the_final_provider_after_retry 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(FakeGatewayLifecycle, "prepare_attempt", choose_provider)
    # 为 mapping_uses_the_final_provider_after_retry 准备 looked_up 场景数据
    looked_up = []

    def load(enterprise: int, provider: int) -> ResponseErrorMapper:
        """Provide different rules so an incorrect first-provider lookup is observable."""
        # The message itself does not choose a provider; only the final attempt identity does.
        looked_up.append((enterprise, provider))
        # 将 ResponseErrorMapper、enterprise、provider、MessageRule 交还调用方，作为 load 的处理结果
        return ResponseErrorMapper(
            enterprise, provider, (MessageRule(provider, "exact", "quota", f"provider-{provider}"),)
        )

    # 保留 (response, lifecycle, _) 的实际执行结果，供 mapping_uses_the_final_provider_after_retry 核对行为
    response, lifecycle, _ = await _invoke_api(
        monkeypatch,
        lambda _: httpx.Response(429, json={"error": {"message": "quota", "code": "original", "type": "vendor"}}),
        protocol=protocol,
        max_attempts=2,
        stream=stream,
        mapper_factory=load,
    )
    # 为 mapping_uses_the_final_provider_after_retry 准备 final 场景数据
    final = max(lifecycle.attempts.values(), key=lambda attempt: attempt.attempt_no)
    # 核对 looked_up、final.enterprise_id 满足 mapping_uses_the_final_provider_after_retry 的预期契约
    assert looked_up == [(final.enterprise_id, 22)]
    # 核对 response.status_code 满足 mapping_uses_the_final_provider_after_retry 的预期契约
    assert response.status_code == 429
    # 核对 response.json 满足 mapping_uses_the_final_provider_after_retry 的预期契约
    assert response.json()["error"] == {"message": "provider-22", "code": "original", "type": "vendor"}
    # 调用 _assert_no_usage_released 完成 test_mapping_uses_the_final_provider_after_retry 此阶段的边界操作
    _assert_no_usage_released(lifecycle, 2)


@pytest.mark.parametrize("protocol", _PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("language", ["en", "zh-CN"])
async def test_local_http_pool_busy_releases_without_retry(
    monkeypatch: pytest.MonkeyPatch, protocol: str, stream: bool, language: str
) -> None:
    """三个协议在池忙时返回 503，不把未发送请求计费或换号重试。"""
    # 经过真实入口、适配器和状态机；仅用 HTTPX 的池等待异常替代实际网络。
    calls = 0

    def saturated(request: httpx.Request) -> httpx.Response:
        """模拟尚未取得连接的本地饱和。"""
        # 即使准入允许三次尝试，本地池忙也只允许尝试一次。
        nonlocal calls
        # 推进 calls 的累计状态，让后续判定包含本轮处理结果
        calls += 1
        # 终止 saturated 此条失败路径，将异常交给调用方决定后续处理
        raise httpx.PoolTimeout("local pool full", request=request)

    # 为 local_http_pool_busy_releases_without_retry 准备 token 场景数据
    token = proxy_api._current_language.set(language)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 (response, lifecycle, limiter) 的实际执行结果，供 local_http_pool_busy_releases_without_retry 核对行为
        response, lifecycle, limiter = await _invoke_api(
            monkeypatch, saturated, protocol=protocol, max_attempts=3, stream=stream
        )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 不把本例语言上下文泄漏给其他请求测试。
        proxy_api._current_language.reset(token)

    # 核对 response.status_code、response.headers 满足 local_http_pool_busy_releases_without_retry 的预期契约
    assert response.status_code == 503 and response.headers["retry-after"] == "1"
    # 核对 response.json 满足 local_http_pool_busy_releases_without_retry 的预期契约
    assert response.json()["error"]["code"] == "upstream_pool_busy"
    # 核对 proxy_api.get_message、language、response.json 满足 local_http_pool_busy_releases_without_retry 的预期契约
    assert response.json()["error"]["message"] == proxy_api.get_message("upstream_pool_busy", lang=language)
    # 核对 response.json 满足 local_http_pool_busy_releases_without_retry 的预期契约
    assert response.json()["error"]["message"] != "upstream_pool_busy"
    # 核对 calls 满足 local_http_pool_busy_releases_without_retry 的预期契约
    assert calls == 1
    # 调用 _assert_no_usage_released 完成 test_local_http_pool_busy_releases_without_retry 此阶段的边界操作
    _assert_no_usage_released(lifecycle, 1)
    # 核对 local_http_pool_busy_releases_without_retry 的调用或失败契约，防止仅返回成功而漏验副作用
    limiter.release.assert_awaited_once_with("user-lease")


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("capacity_failure", ["no_schedulable_account", "provider_cap_exceeded"])
async def test_original_rejection_survives_lost_fallback_capacity(monkeypatch, stream, capacity_failure):
    original = FakeGatewayLifecycle.prepare_attempt
    calls = []

    async def prepare(self, command):
        if command.attempt_no == 2:
            raise GatewayStateError(capacity_failure, status_code=503)
        return await original(self, command)

    def rejected(request):
        calls.append(request)
        return httpx.Response(
            429,
            json={"error": {"code": "rate_limit", "message": "Busy"}},
            headers={"retry-after": "6", "x-request-id": "provider-request-1", "set-cookie": "private=1"},
        )

    monkeypatch.setattr(FakeGatewayLifecycle, "prepare_attempt", prepare)
    result, lifecycle, limiter = await _invoke_api(
        monkeypatch, rejected, protocol="openai_chat", max_attempts=2, stream=stream
    )
    assert len(calls) == len(lifecycle.attempts) == 1
    assert result.status_code == 429 and result.headers["retry-after"] == "6"
    assert result.headers["x-upstream-request-id"] == "provider-request-1"
    assert result.json()["error"]["code"] == "rate_limit"
    assert "set-cookie" not in result.headers
    assert not lifecycle.usage_amounts and not lifecycle.outbox
    limiter.release.assert_awaited_once_with("user-lease")
