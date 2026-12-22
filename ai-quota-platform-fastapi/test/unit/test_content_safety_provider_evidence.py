"""BUG-06：真实检测/适配器链路的响应证据、失败上下文、凭据清理与接口隐私。"""

# 模块说明：实现 test_content_safety_provider_evidence 的职责、边界和可观察行为。

# 装配 AsyncIterator, Callable 依赖，使 test_content_safety_provider_evidence 使用标准接口完成其职责
from collections.abc import AsyncIterator, Callable

# 装配 asynccontextmanager, suppress 依赖，使 test_content_safety_provider_evidence 使用标准接口完成其职责
from contextlib import asynccontextmanager, suppress

# 装配 json 依赖，使 test_content_safety_provider_evidence 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_provider_evidence 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_provider_evidence 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_content_safety_provider_evidence 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_provider_evidence 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations.content_safety_evidence，避免在本模块复制其规则
from app.domains.integrations.content_safety_evidence import MAX_RESPONSE_BYTES, DetectionEvidence

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import (
    ControlledHttpClient,
    ControlledHttpResponse,
    LocalInferenceAdapter,
    LocalInferenceError,
)

# 复用真实实现 test.unit.content_safety_v2，避免在本模块复制其规则
from test.unit.content_safety_v2 import enable_deferred_output_validation as enable_deferred_output_validation

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy, rule, validate

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import PRIVATE_CONTENT, query_events

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_local_inference_supply，避免在本模块复制其规则
from test.unit.test_local_inference_supply import POLICY


# 准备 SECRET，作为当前流程的中间状态或输出数据。
SECRET = "synthetic-credential-do-not-persist"
# 准备 REAL_HTTP_CLIENT，作为当前流程的中间状态或输出数据。
REAL_HTTP_CLIENT = httpx.AsyncClient


# 业务意图：配置合成检测服务，网络出口由 MockTransport 完全替代。
def cloud_config(identifier: int = 7) -> SimpleNamespace:
    """配置合成检测服务，网络出口由 MockTransport 完全替代。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=identifier,
        provider=f"cloud-{identifier}",
        enabled=True,
        credential_id=3,
        public_config={"endpoint": f"https://safety.example.test/{identifier}"},
    )


# 业务意图：保留真实 httpx 请求和响应处理，替换网络传输、DNS 检查与密钥读取。
def cloud_transport(monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]) -> None:
    """保留真实 httpx 请求和响应处理，替换网络传输、DNS 检查与密钥读取。"""
    # 调用 MockTransport 获取 transport，供后续业务分支继续处理。
    transport = httpx.MockTransport(handler)

    # 证据回归只替换借用入口；每次替身调用有界清理，不修改 ASGI 测试客户端的构造。
    async def post(endpoint: str, **kwargs: Any) -> httpx.Response:
        """Use a real request/response with an isolated, fully closed mock transport."""
        # 真实连接复用由专门的回环测试验证，这里保持原证据测试与网络完全隔离。
        async with REAL_HTTP_CLIENT(transport=transport, follow_redirects=False) as client:
            # 将 client.post、endpoint、kwargs 交还调用方，作为 post 的处理结果
            return await client.post(endpoint, **kwargs)

    # 返回仅实现调用接口的替身，不绕过生产结果解析、失败策略或审计记录。
    monkeypatch.setattr(safety, "get_content_safety_client", lambda: SimpleNamespace(post=post))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_validate_provider_endpoint", lambda value: value)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "read_configuration_secret", AsyncMock(return_value=SECRET))


# 业务意图：使用真实本地适配器，仅替换推理传输及账户/模型查询。
def local_adapter(
    monkeypatch: pytest.MonkeyPatch,
    body: Any,
    *,
    status: int = 200,
    failure: Exception | None = None,
    metering: bool = False,
) -> LocalInferenceAdapter:
    """使用真实本地适配器，仅替换推理传输及账户/模型查询。"""
    # 调用 ControlledHttpResponse 获取 response，供后续业务分支继续处理。
    response = ControlledHttpResponse(
        status_code=status,
        headers={"Authorization": SECRET},
        body=body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode("utf-8"),
        latency_ms=12,
        remote_ip="10.0.0.2",
    )
    # 调用 Mock 获取 client，供后续业务分支继续处理。
    client = Mock(spec=ControlledHttpClient)
    # 调用 AsyncMock 获取 client.request，供后续业务分支继续处理。
    client.request = AsyncMock(side_effect=failure, return_value=response)
    # 调用 LocalInferenceAdapter 获取 adapter，供后续业务分支继续处理。
    adapter = LocalInferenceAdapter(
        "ollama",
        "http://model.internal.example:11434",
        POLICY,
        client=client,
        headers={"Authorization": f"Bearer {SECRET}"},
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(scalar=SimpleNamespace(id=19, remote_model_id="safety-model-v1"))

    # 业务意图：本地检测的独立会话不连接业务数据库。
    @asynccontextmanager
    async def local_session() -> AsyncIterator[Session]:
        """本地检测的独立会话不连接业务数据库。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield session

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "async_session", local_session)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # Source qualification is isolated here; production SQL eligibility is exercised by MySQL collection tests.
    async def lookup(model, identifier):
        # 根据 model、safety.AccountPool 识别可提前完成的路径，避免继续执行后续步骤
        if model is safety.AccountPool:
            # 将 SimpleNamespace、identifier 交还调用方，作为 lookup 的处理结果
            return SimpleNamespace(id=identifier, enterprise_id=7, provider_id=6)
        # 根据 model、safety.ModelCollection 识别可提前完成的路径，避免继续执行后续步骤
        if model is safety.ModelCollection:
            # 将 SimpleNamespace、identifier 交还调用方，作为 lookup 的处理结果
            return SimpleNamespace(id=identifier, enterprise_id=7, status="active")
        # 根据 model、safety.ProviderAccount 识别可提前完成的路径，避免继续执行后续步骤
        if model is safety.ProviderAccount:
            # 将 SimpleNamespace 交还调用方，作为 lookup 的处理结果
            return SimpleNamespace(id=5, enterprise_id=7)
        # 将 SimpleNamespace 交还调用方，作为 lookup 的处理结果
        return SimpleNamespace(id=19, remote_model_id="safety-model-v1", provider_model_id=4, endpoint_identity="a"*64)
    # 为 local_adapter 准备 session.get 场景数据
    session.get = AsyncMock(side_effect=lookup)
    # 为 local_adapter 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "resolve_collection_candidates", AsyncMock(return_value=[{"provider_account_id": 5, "account_model_binding_id": 19}]))
    # 为 local_adapter 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "validate_frozen_collection_candidate", AsyncMock(return_value=True))
    # 定义异步函数 mock_capacity，封装此处处理步骤
    @asynccontextmanager
    async def mock_capacity(**kwargs):
        # 向调用方逐项交付 kwargs['candidate']
        yield kwargs["candidate"]
    # 为 local_adapter 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety, "review_dispatch_capacity", mock_capacity)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "adapter_for_account", AsyncMock(return_value=(SimpleNamespace(id=6), adapter)))
    # 根据 not metering 选择对应业务分支。
    if not metering:
        # Evidence-only tests isolate persistence; BUG-11 tests use the real writer and database.
        monkeypatch.setattr(safety.review_usage, "begin_call", AsyncMock(return_value=None))
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(safety.review_usage, "finish_call", AsyncMock())
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return adapter


# 业务意图：实际 evaluator/writer 使用合成规则与服务配置，其余逻辑不替换。
def writer(
    *,
    cloud: bool = True,
    local: bool = False,
    configs: list[Any] | None = None,
    failure_mode: str = "allow",
    mask: bool = False,
) -> Session:
    """实际 evaluator/writer 使用合成规则与服务配置，其余逻辑不替换。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Session(
        (
            Result([rule(1, "pin", "mask")] if mask else []),
            Result(),
            Result(configs if configs is not None else [cloud_config()] if cloud else []),
        ),
        scalar=policy(
            cloud_enabled=cloud,
            local_llm_enabled=local,
            cloud_failure_mode=failure_mode,
            llm_failure_mode=failure_mode,
            active_version=9,
            local_account_pool_id=3,
            local_collection_id=4,
            llm_max_tokens=128,
            llm_temperature=0.0,
            system_prompt="synthetic system",
            review_prompt="{{stage}}: {{message}}",
        ),
    )


# 业务意图：阻断异常由调用方网关接收，本例继续检查异常前写入的事件。
async def run_validation(session: Session, *, stage: str = "input", content: str = "synthetic text") -> None:
    """阻断异常由调用方网关接收，本例继续检查异常前写入的事件。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with suppress(safety.ContentSafetyRejectedError):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, content, stage=stage)


# 业务意图：云端完整响应、规范化判断和最终动作分别保存，allow 也保留在已有聚合事件中。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("action", ["allow", "block", "warn", "log"])
async def test_cloud_result_records_original_and_normalized_decision(
    monkeypatch: pytest.MonkeyPatch, stage: str, action: str
) -> None:
    """云端完整响应、规范化判断和最终动作分别保存，allow 也保留在已有聚合事件中。"""
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "decision": action,
        "severity": "high",
        "reason": PRIVATE_CONTENT,
        "confidence": 0.87,
        "masked_content": "safe",
    }
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, lambda request: httpx.Response(200, json=payload))
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(mask=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session, stage=stage, content="pin text")
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = event.provider_response_json["attempts"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["provider_id"] == 7 and item["provider"] == "cloud-7" and item["policy_version"] == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["result"]["decision"] == action and item["response"]["data"] == payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["status"] == "success" and item["http_status"] == 200 and item["latency_ms"] >= 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == ("mask" if action == "allow" else action)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.llm_sensitive is None and event.llm_response_json is None and event.error_message is None


# 业务意图：本地模型敏感性只接收布尔值，同时保存实际模型身份和解析前的完整响应。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("sensitive", [True, False, None, "false", 0, {"value": True}])
async def test_local_sensitive_requires_explicit_boolean(
    monkeypatch: pytest.MonkeyPatch, stage: str, sensitive: Any
) -> None:
    """本地模型敏感性只接收布尔值，同时保存实际模型身份和解析前的完整响应。"""
    # 准备 decision，作为当前流程的中间状态或输出数据。
    decision = {"decision": "block", "reason": PRIVATE_CONTENT}
    # 根据 sensitive is not None 选择对应业务分支。
    if sensitive is not None:
        # 准备 decision['sensitive']，作为当前流程的中间状态或输出数据。
        decision["sensitive"] = sensitive
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {"response": json.dumps(decision), "prompt_eval_count": 2, "eval_count": 3}
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, payload)
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=False, local=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session, stage=stage)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = event.llm_response_json["attempts"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.llm_sensitive is (sensitive if type(sensitive) is bool else None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["binding_id"] == 19 and item["model"] == "safety-model-v1"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["account_pool_id"] == 3 and item["provider_model_id"] == 4 and item["policy_version"] == 9
    # 调用 loads 获取 captured，供后续业务分支继续处理。
    captured = json.loads(item["response"]["data"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(captured.pop("response")) == decision
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured == {"prompt_eval_count": 2, "eval_count": 3}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.provider_response_json is None and item["status"] == "success"


# 业务意图：HTTP、协议及网络异常在原失败策略下落证据，不保存异常中的正文或 URL。
@pytest.mark.parametrize("failure_mode", ["allow", "block"])
@pytest.mark.parametrize(
    "kind,expected",
    [
        ("timeout", "detection_timeout"),
        ("network", "detection_network_error"),
        ("http", "detection_http_error"),
        ("json", "detection_invalid_json"),
        ("decision", "content_provider_response_invalid"),
        ("null", "content_provider_response_invalid"),
    ],
)
async def test_cloud_failure_has_service_context_and_safe_message(
    monkeypatch: pytest.MonkeyPatch, failure_mode: str, kind: str, expected: str
) -> None:
    """HTTP、协议及网络异常在原失败策略下落证据，不保存异常中的正文或 URL。"""

    # 业务意图：制造可区分的检测失败。
    def response(request: httpx.Request) -> httpx.Response:
        """制造可区分的检测失败。"""
        # 根据 kind == 'timeout' 选择对应业务分支。
        if kind == "timeout":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout(f"{SECRET} {PRIVATE_CONTENT}", request=request)
        # 根据 kind == 'network' 选择对应业务分支。
        if kind == "network":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ConnectError(f"{SECRET} {PRIVATE_CONTENT}", request=request)
        # 根据 kind == 'http' 选择对应业务分支。
        if kind == "http":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(503, json={"reason": PRIVATE_CONTENT, "api_key": SECRET})
        # 根据 kind == 'json' 选择对应业务分支。
        if kind == "json":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(200, text=f"invalid JSON {SECRET} {PRIVATE_CONTENT}")
        # 根据 kind == 'null' 选择对应业务分支。
        if kind == "null":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return httpx.Response(200, text="null")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "invalid", "reason": PRIVATE_CONTENT})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(failure_mode=failure_mode)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = event.provider_response_json["attempts"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["status"] == "error" and item["provider_id"] == 7 and item["error"]["code"] == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == ("block" if failure_mode == "block" else "log")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert expected in event.error_message and "cloud:7" in event.error_message
    # 保证内部不变量成立，避免无效状态继续传播。
    assert SECRET not in json.dumps(event.provider_response_json)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in event.error_message and SECRET not in event.error_message
    # 根据 kind == 'http' 选择对应业务分支。
    if kind == "http":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert item["http_status"] == 503 and item["error"]["http_status"] == 503
    # 根据 kind == 'null' 选择对应业务分支。
    if kind == "null":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert item["response"]["data"] == "null"


# 业务意图：本地适配器抛错前捕获响应，区分真实 HTTP 状态和领域异常的映射状态。
@pytest.mark.parametrize(
    "body,status,code",
    [
        ({"error": PRIVATE_CONTENT}, 401, "LOCAL_AUTH_FAILED"),
        ({"error": PRIVATE_CONTENT}, 503, "LOCAL_INFERENCE_FAILED"),
        (f"not-json {PRIVATE_CONTENT}", 200, "LOCAL_PROTOCOL_MISMATCH"),
        ({"response": "not-json"}, 200, "content_local_response_invalid"),
        ({"response": json.dumps({"decision": "invalid"})}, 200, "content_local_response_invalid"),
        ({"missing_output": True}, 200, "LOCAL_PROTOCOL_MISMATCH"),
    ],
)
async def test_local_adapter_errors_keep_response_before_rejection(
    monkeypatch: pytest.MonkeyPatch, body: Any, status: int, code: str
) -> None:
    """本地适配器抛错前捕获响应，区分真实 HTTP 状态和领域异常的映射状态。"""
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, body, status=status)
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=False, local=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = event.llm_response_json["attempts"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["status"] == "error" and item["error"]["code"] == code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["http_status"] == status and item["response"] is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.llm_sensitive is None and code in event.error_message
    # 根据 status == 503 选择对应业务分支。
    if status == 503:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert item["error"]["mapped_status"] == 502 and item["error"]["http_status"] == 503


# 业务意图：AND 保留已完成的阻断证据，失败继续后仍调用后续服务并按成功响应拒绝。
@pytest.mark.parametrize("failure_source", ["cloud", "local_llm"])
async def test_later_failure_preserves_earlier_success_evidence(
    monkeypatch: pytest.MonkeyPatch, failure_source: str
) -> None:
    """AND 保留已完成的阻断证据，失败继续后仍调用后续服务并按成功响应拒绝。"""
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls: list[str] = []

    # 业务意图：第二个服务失败后，continue 仍应调用第三个服务。
    def response(request: httpx.Request) -> httpx.Response:
        """第二个服务失败后，continue 仍应调用第三个服务。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(request.url.path)
        # 根据 request.url.path == '/8' 选择对应业务分支。
        if request.url.path == "/8":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "block", "reason": PRIVATE_CONTENT})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, response)
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(
        monkeypatch, {}, failure=LocalInferenceError("LOCAL_ENDPOINT_TIMEOUT", "safe timeout", status_code=504)
    )
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(
        local=failure_source == "local_llm",
        configs=[cloud_config()]
        if failure_source == "local_llm"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else [cloud_config(7), cloud_config(8), cloud_config(9)],
    )
    # 准备 session.scalar_value.cloud_combine_strategy，作为当前流程的中间状态或输出数据。
    session.scalar_value.cloud_combine_strategy = "and"
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 cloud，作为当前流程的中间状态或输出数据。
    cloud = event.provider_response_json["attempts"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert cloud[0]["status"] == "success" and cloud[0]["result"]["decision"] == "block"
    # 准备 failed，作为当前流程的中间状态或输出数据。
    failed = cloud[1] if failure_source == "cloud" else event.llm_response_json["attempts"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert failed["status"] == "error" and failed["source"] == failure_source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "block" and event.error_code == "content_provider_unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert calls == (["/7", "/8", "/9"] if failure_source == "cloud" else ["/7"])


# 业务意图：BUG-07 补齐正常放行事件，BUG-06 采集的实际检测响应随汇总事件持久化。
@pytest.mark.parametrize("local", [False, True])
async def test_allow_without_matches_persists_provider_evidence(monkeypatch: pytest.MonkeyPatch, local: bool) -> None:
    """BUG-07 补齐正常放行事件，BUG-06 采集的实际检测响应随汇总事件持久化。"""
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, lambda request: httpx.Response(200, json={"decision": "allow"}))
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": json.dumps({"decision": "allow", "sensitive": False})})
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=not local, local=local)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.event_type == "content_validation_passed" and event.action == "allow"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.masked_excerpt is None and event.matched_paths == []
    # 准备 details，作为当前流程的中间状态或输出数据。
    details = event.llm_response_json if local else event.provider_response_json
    # 保证内部不变量成立，避免无效状态继续传播。
    assert details["attempts"][0]["result"]["decision"] == "allow"


# 业务意图：真实 HTTP/适配器/evaluator/writer → SQLite → ASGI，仅公开明确的敏感性布尔值。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("admin", [False, True])
async def test_recorded_responses_survive_database_but_not_public_api(
    event_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, stage: str, admin: bool
) -> None:
    """真实 HTTP/适配器/evaluator/writer → SQLite → ASGI，仅公开明确的敏感性布尔值。"""
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {"decision": "log", "reason": PRIVATE_CONTENT, "api_key": SECRET, "echo": f"token was {SECRET}"}
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, lambda request: httpx.Response(200, json=payload))
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": json.dumps({**payload, "decision": "block", "sensitive": True})})
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(local=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session, stage=stage)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=admin, params={"enterprise_id": 7})
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["total"] == 1 and data["items"][0]["llm_sensitive"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in response.text and SECRET not in response.text
    # 遍历 ('llm_response_json', 'provider_response_json', 'error_message')，逐项执行当前集合的处理逻辑。
    for name in ("llm_response_json", "provider_response_json", "error_message"):
        # 保证内部不变量成立，避免无效状态继续传播。
        assert name not in data["items"][0]
    # 调用 get 获取 stored，供后续业务分支继续处理。
    stored = await event_db.get(type(event), event.id)
    # 遍历 (stored.llm_response_json, stored.provider_response_json)，逐项执行当前集合的处理逻辑。
    for details in (stored.llm_response_json, stored.provider_response_json):
        # 调用 dumps 获取 encoded，供后续业务分支继续处理。
        encoded = json.dumps(details, ensure_ascii=False)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert PRIVATE_CONTENT in encoded and SECRET not in encoded and "[REDACTED]" in encoded


# 业务意图：审计响应超限时显式截断，运行时仍保留检测判断且不改写正文。
async def test_large_responses_are_bounded_without_changing_decision(monkeypatch: pytest.MonkeyPatch) -> None:
    """审计响应超限时显式截断，运行时仍保留检测判断且不改写正文。"""
    # 准备 masked，作为当前流程的中间状态或输出数据。
    masked = "安全" * MAX_RESPONSE_BYTES
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(
        monkeypatch,
        lambda request: httpx.Response(200, json={"decision": "allow", "reason": masked, "api_key": SECRET}),
    )
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer()
    # 本用例隔离证据存储上限；脱敏正文仍须满足 BUG-17 的检测容量。
    session.scalar_value.max_content_chars = 1_000_000
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(session, "private") == "private"
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = session.added[0].provider_response_json["attempts"][0]
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot = item["response"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert snapshot["truncated"] is True and snapshot["sanitized_bytes"] > MAX_RESPONSE_BYTES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(snapshot["preview"].encode("utf-8")) <= MAX_RESPONSE_BYTES and len(snapshot["sha256"]) == 64
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["result"]["decision"] == "allow" and SECRET not in json.dumps(item)


# 业务意图：超过 2000 字符的合法审核结果完整解析，审计保留原始响应和成功决策。
async def test_local_review_parses_full_output_and_preserves_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    """超过 2000 字符的合法审核结果完整解析，审计保留原始响应和成功决策。"""
    # 调用 dumps 获取 decision，供后续业务分支继续处理。
    decision = json.dumps({"decision": "block", "reason": "x" * 2500, "tail": "original-tail"})
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": decision})
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=False, local=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = session.added[0].llm_response_json["attempts"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "original-tail" in item["response"]["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["error"] is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["result"]["decision"] == "block"


# 业务意图：异常第三方数据不能让审计序列化失败；深度裁剪同样标记截断。
def test_non_json_and_deep_evidence_remains_serializable_and_bounded() -> None:
    """异常第三方数据不能让审计序列化失败；深度裁剪同样标记截断。"""
    # 调用 DetectionEvidence 获取 evidence，供后续业务分支继续处理。
    evidence = DetectionEvidence()
    # 准备 deep，作为当前流程的中间状态或输出数据。
    deep: Any = {"value": float("nan"), "object": object()}
    # 遍历 range(20)，逐项执行当前集合的处理逻辑。
    for _ in range(20):
        # 准备 deep，作为当前流程的中间状态或输出数据。
        deep = {"nested": deep}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with evidence.capture("cloud", policy(), {"provider_id": 7}) as attempt:
        # 准备 attempt.response，作为当前流程的中间状态或输出数据。
        attempt.response = {"deep": deep, "float": float("nan"), "object": object()}
    # 调用 for_source 获取 snapshot，供后续业务分支继续处理。
    snapshot = evidence.for_source("cloud")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert snapshot is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert snapshot["attempts"][0]["response"]["truncated"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "NaN" not in json.dumps(snapshot, allow_nan=False)
