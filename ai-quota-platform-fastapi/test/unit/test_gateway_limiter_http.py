"""Actual proxy HTTP rejection before quota admission for each supported protocol."""

# 装配 Any 依赖，使 test_gateway_limiter_http 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_limiter_http 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_gateway_limiter_http 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_admission as admission

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway_admission，避免在本模块复制其规则
from app.domains.accounting.gateway_admission import ProductionGatewayAdmission

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle, FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateMachine

# 复用真实实现 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
from app.domains.platform.services.user_request_limiter import UserRequestLimiter

# 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
from test.unit.test_be08_gateway_admission_acceptance import Factory, Session, common


@pytest.mark.parametrize("language", ["zh-CN", "en"])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    ("protocol", "path"),
    [("openai_chat", "/v1/chat/completions"), ("openai_responses", "/v1/responses"),
     ("anthropic_messages", "/v1/messages")],
)
async def test_http_limiter_failure_is_retryable_and_never_dispatches(
    monkeypatch: pytest.MonkeyPatch, language: str, stream: bool, protocol: str, path: str,
) -> None:
    """All protocol/stream paths return a localized 503 with no upstream work."""
    # 身份与内容端口可控，真实限流器、准入和 HTTP 错误映射保持生产实现。
    _, _, _, services = common()
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 services['user_request_limiter'] 场景数据
    services["user_request_limiter"] = UserRequestLimiter(None)
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 factory 场景数据
    factory = Factory(Session())
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 production 场景数据
    production = ProductionGatewayAdmission(factory, services)
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(admission, "validate_content", AsyncMock(side_effect=lambda _db, **kw: kw["value"]))
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 lifecycle 场景数据
    lifecycle = FakeGatewayLifecycle()
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 blocked_machine 场景数据
    blocked_machine = GatewayStateMachine(lifecycle, FakeUpstream())
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 runtime 场景数据
    runtime: dict[str, Any] = {
        **services, "session_factory": factory, "gateway_admission": production,
        "gateway_state_machine": blocked_machine,
    }

    # 流式适配器同样使用生产准入，失败发生在打开上游之前。
    from app.domains.accounting.gateway_streaming import ProductionGatewayStreamAdapter

    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 runtime['gateway_stream'] 场景数据
    runtime["gateway_stream"] = ProductionGatewayStreamAdapter(
        session_factory=factory, admission=production, machine=blocked_machine,
        user_request_limiter=services["user_request_limiter"],
    )
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value=runtime))
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 app 场景数据
    app = FastAPI()
    # 调用 app.include_router 完成 test_http_limiter_failure_is_retryable_and_never_dispatches 此阶段的边界操作
    app.include_router(proxy_api.router)
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 body 场景数据
    body = {"model": "gpt", "stream": stream, "messages": [{"role": "user", "content": "hello"}], "max_tokens": 32}
    # 依据 protocol 区分处理路径，保证 test_http_limiter_failure_is_retryable_and_never_dispatches 只执行适用分支
    if protocol == "openai_responses":
        # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 body 场景数据
        body = {"model": "gpt", "stream": stream, "input": "hello", "max_output_tokens": 32}
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 token 场景数据
    token = proxy_api._current_language.set(language)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
            # 保留 response 的实际执行结果，供 http_limiter_failure_is_retryable_and_never_dispatches 核对行为
            response = await client.post(
                path, json=body,
                headers={"Authorization": "Bearer sk-test", "x-api-key": "sk-test", "anthropic-version": "2023-06-01"},
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 proxy_api._current_language.reset 完成 test_http_limiter_failure_is_retryable_and_never_dispatches 此阶段的边界操作
        proxy_api._current_language.reset(token)
    # 核对 response.status_code 满足 http_limiter_failure_is_retryable_and_never_dispatches 的预期契约
    assert response.status_code == 503
    # 核对 response.json 满足 http_limiter_failure_is_retryable_and_never_dispatches 的预期契约
    assert response.json()["error"]["code"] == "USER_LIMIT_BACKEND_UNAVAILABLE"
    # 核对 response.headers 满足 http_limiter_failure_is_retryable_and_never_dispatches 的预期契约
    assert response.headers["retry-after"] == "1"
    # 为 http_limiter_failure_is_retryable_and_never_dispatches 准备 error 场景数据
    error = response.json()["error"]
    # 核对 error 满足 http_limiter_failure_is_retryable_and_never_dispatches 的预期契约
    assert error["code"] == "USER_LIMIT_BACKEND_UNAVAILABLE"
    # 核对 language、error 满足 http_limiter_failure_is_retryable_and_never_dispatches 的预期契约
    assert ("限流" in error["message"]) if language == "zh-CN" else ("temporarily unavailable" in error["message"])
    # 核对 lifecycle.requests 满足 http_limiter_failure_is_retryable_and_never_dispatches 的预期契约
    assert not lifecycle.requests
    # 核对 lifecycle.events 满足 http_limiter_failure_is_retryable_and_never_dispatches 的预期契约
    assert not lifecycle.events
