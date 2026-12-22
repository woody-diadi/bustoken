"""Production gateway mapper, routing, HTTP, and stream-boundary contracts."""

# 模块说明：实现 test_be08_gateway_adapters 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Callable 依赖，使 test_be08_gateway_adapters 使用标准接口完成其职责
from collections.abc import Callable

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_gateway_adapters 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 json 依赖，使 test_be08_gateway_adapters 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_gateway_adapters 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_be08_gateway_adapters 使用标准接口完成其职责
from typing import Any

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_be08_gateway_adapters 使用标准接口完成其职责
import pytest

# 供应商协议能力仍由生产准入边界检查。
from app.domains.accounting.gateway_admission import _provider_supports

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import (
    _db,
    _scope_from_json,
    _utc,
    attempt_state_from_model,
    request_state_from_model,
)

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AttemptLifecycleStatus,
    ConsumptionDisposition,
    UpstreamDispatchCommand,
    UpstreamDispatchError,
)

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import (
    ProductionHttpByteStream,
    ProductionHttpUpstream,
    adapt_outbound_body,
    protocol_endpoint,
)

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderModel

# 测试使用相同的无 Cookie 客户端构造，仅把网络替换成内存 transport。
from app.utils.upstream_client import create_upstream_client


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 8, 8, 0, tzinfo=UTC)
# 准备 HASH，作为当前流程的中间状态或输出数据。
HASH = "a" * 64


# 保留供应商协议边界，路由条件由共享评估器的行为测试覆盖。
def test_provider_capabilities_match_requested_protocol() -> None:
    """验证供应商的声明协议与自定义白名单。"""
    # 调用 Provider 获取 openai，供后续业务分支继续处理。
    openai = Provider(provider_type="openai", adapter_config={})
    # 调用 Provider 获取 anthropic，供后续业务分支继续处理。
    anthropic = Provider(provider_type="anthropic", adapter_config={})
    # 调用 Provider 获取 custom，供后续业务分支继续处理。
    custom = Provider(
        provider_type="custom",
        adapter_config={"supported_protocols": ["anthropic_messages"]},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _provider_supports(openai, "openai_chat")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not _provider_supports(openai, "anthropic_messages")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _provider_supports(anthropic, "anthropic_messages")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _provider_supports(custom, "anthropic_messages")


# 业务意图：验证 方法 test_gateway_orm_mappers_restore_frozen_request_and_attempt_bindings 覆盖的业务场景、约束条件和异常边界。
def test_gateway_orm_mappers_restore_frozen_request_and_attempt_bindings() -> None:
    """验证 方法 test_gateway_orm_mappers_restore_frozen_request_and_attempt_bindings 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope = {
        "accounting_scope": "department",
        "user_id": 9,
        "user_primary_department_id": 3,
        "access_key_id": 11,
        "department_id": 3,
        "attributes": {"source": "test"},
    }
    # 准备 candidate，作为当前流程的中间状态或输出数据。
    candidate = {
        "candidate_checksum": HASH,
        "candidates": [{"provider_account_id": 4}],
    }
    # 调用 GatewayRequest 获取 row，供后续业务分支继续处理。
    row = GatewayRequest(
        request_id="req-1",
        enterprise_id=7,
        access_key_id=11,
        user_id=9,
        user_primary_department_id=3,
        accounting_scope="department",
        department_id=3,
        client_type="openai_chat",
        client_idempotency_key="idem",
        request_payload_hash=HASH,
        requested_model_raw="gpt-5",
        stream=False,
        scope_snapshot=scope,
        quota_account_id=5,
        routing_policy_id=6,
        routing_policy_version=2,
        routing_candidate_snapshot=candidate,
        estimate_snapshot={"retry_policy": {"max_billable_attempts": 3}},
        status="reserved",
        received_at=NOW,
        admitted_at=NOW,
        estimated_quota_eq="1.5",
        accumulated_quota_eq="0.25",
        billable_attempt_count=1,
    )
    # 调用 request_state_from_model 获取 state，供后续业务分支继续处理。
    state = request_state_from_model(row, None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert state.quota_reservation_id is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert state.admission_context.max_billable_attempts == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert state.admission_context.scope_snapshot.attributes == {"source": "test"}
    # 保证内部不变量成立，避免无效状态继续传播。
    # 请求状态不再携带旧目录估值对象，路线准备只能依赖准入冻结的计费契约。
    assert not hasattr(state, "valuation")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _scope_from_json(scope).department_id == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _utc(NOW.replace(tzinfo=None)) == NOW
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db(NOW).tzinfo is None

    # 调用 ProviderAttempt 获取 attempt，供后续业务分支继续处理。
    attempt = ProviderAttempt(
        enterprise_id=7,
        request_id="req-1",
        attempt_no=1,
        provider_id=2,
        provider_scope_key="enterprise:7",
        account_id=4,
        account_scope_key="enterprise:7",
        provider_model_id=8,
        served_collection_id=10,
        valuation_model_id=10,
        quota_reservation_id=22,
        quota_eq_pricing_rule_id=23,
        pricing_rule_checksum=HASH,
        pricing_snapshot={"route": {"provider_account_id": 4}, "upstream_model_name": "frozen-account-model"},
        remote_model_id="frozen-account-model",
        estimated_quota_eq="1.5",
        status="dispatching",
        prepared_at=NOW,
        heartbeat_at=NOW,
        outbound_payload_hash=HASH,
        upstream_idempotency_key="upstream-1",
        may_have_consumed=True,
        first_byte_received=False,
        dispatch_started_at=NOW,
        reconciliation_required=False,
        cost_version_id_at_dispatch=13,
        cost_resolution_status="resolved",
    )
    # 调用 attempt_state_from_model 获取 attempt_state，供后续业务分支继续处理。
    attempt_state = attempt_state_from_model(attempt, protocol="openai_chat")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt_state.status is AttemptLifecycleStatus.DISPATCHING
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt_state.provider_account_id == 4
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt_state.quota_reservation_id == 22
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt_state.pricing_rule_id == 23
    # 保证内部不变量成立，避免无效状态继续传播。
    assert attempt_state.cost_version_id_at_dispatch == 13
    assert attempt_state.provider_model_name == "frozen-account-model"


# 业务意图：验证 方法 test_protocol_endpoint_and_outbound_body_are_allowlisted_and_non_mutating 覆盖的业务场景、约束条件和异常边界。
def test_protocol_endpoint_and_outbound_body_are_allowlisted_and_non_mutating() -> None:
    """验证 方法 test_protocol_endpoint_and_outbound_body_are_allowlisted_and_non_mutating 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 original，作为当前流程的中间状态或输出数据。
    original = {"model": "alias", "messages": [], "stream": False}
    # 调用 adapt_outbound_body 获取 body，供后续业务分支继续处理。
    body = adapt_outbound_body(
        original,
        protocol="openai_chat",
        provider_model_name="provider-model",
        stream=True,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert original["model"] == "alias"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["stream_options"] == {"include_usage": True}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert protocol_endpoint("https://api.example.test/v1", "openai_chat") == (
        "https://api.example.test/v1/chat/completions"
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert protocol_endpoint("https://api.example.test/root", "anthropic_messages").endswith("/root/v1/messages")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert protocol_endpoint("https://api.example.test", "openai_responses").endswith("/v1/responses")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UpstreamDispatchError, match="client_protocol_unsupported"):
        # 调用 protocol_endpoint 完成当前阶段的外部交互或状态处理。
        protocol_endpoint("https://api.example.test", "unknown")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UpstreamDispatchError, match="provider_base_url_invalid"):
        # 调用 protocol_endpoint 完成当前阶段的外部交互或状态处理。
        protocol_endpoint("https://user:secret@example.test", "openai_chat")


# 业务意图：为测试场景构造 方法 command 所需的输入、状态或替身。
def command(
    protocol="openai_chat",
    *,
    credits_usage_json_pointer=None,
) -> UpstreamDispatchCommand:
    """为测试场景构造 方法 command 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UpstreamDispatchCommand(
        enterprise_id=7,
        request_id="req-1",
        attempt_no=1,
        provider_id=2,
        provider_scope_key="enterprise:7",
        provider_account_id=4,
        account_scope_key="enterprise:7",
        provider_model_id=8,
        served_collection_id=10,
        valuation_model_id=10,
        protocol=protocol,
        outbound_body={"model": "alias", "messages": []},
        upstream_idempotency_key="upstream-1",
        # Keep transport classification tests independent from the wall clock.
        deadline=datetime.now(UTC) + timedelta(minutes=5),
    )


# 业务意图：为测试场景构造 方法 upstream_with_transport 所需的输入、状态或替身。
def upstream_with_transport(
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx.Request], Any] | None,
    *,
    max_bytes: int = 1024,
    health_policy=None,
    client: httpx.AsyncClient | None = None,
) -> ProductionHttpUpstream:
    """为测试场景构造 方法 upstream_with_transport 所需的输入、状态或替身。"""
    # 默认只分配不持有套接字的 MockTransport；池生命周期测试可注入显式管理的客户端。
    if client is None:
        # 核对 handler 满足 upstream_with_transport 的预期契约
        assert handler is not None
        # 为 upstream_with_transport 准备 client 场景数据
        client = create_upstream_client(transport=httpx.MockTransport(handler))
    # 为 upstream_with_transport 准备 adapter 场景数据
    adapter = ProductionHttpUpstream(
        SimpleNamespace(),
        SimpleNamespace(),
        max_response_bytes=max_bytes,
        client=client,
    )
    # 调用 Provider 获取 provider，供后续业务分支继续处理。
    provider = Provider(
        id=2,
        provider_type="openai",
        api_base_url="https://api.example.test",
        adapter_config={},
        request_timeout_ms=30000,
    )
    # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
    account = ProviderAccount(id=4, base_url=None)
    # 调用 ProviderModel 获取 model，供后续业务分支继续处理。
    model = ProviderModel(id=8, model_name="provider-model")
    # 调用 SimpleNamespace 获取 credential，供后续业务分支继续处理。
    credential = SimpleNamespace(headers={"authorization": "Bearer resolved"}, query={})

    # 业务意图：为测试场景构造 方法 load_binding 所需的输入、状态或替身。
    async def load_binding(_command):
        """为测试场景构造 方法 load_binding 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return provider, account, model, credential, health_policy

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(adapter, "_load_binding", load_binding)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return adapter


# 业务意图：验证 方法 test_http_upstream_normalizes_usage_and_filters_response_headers 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_http_upstream_normalizes_usage_and_filters_response_headers(monkeypatch) -> None:
    """验证 方法 test_http_upstream_normalizes_usage_and_filters_response_headers 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(request_value: httpx.Request):
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert request_value.url.path == "/v1/chat/completions"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert request_value.headers["authorization"] == "Bearer resolved"
        # 调用 loads 获取 sent，供后续业务分支继续处理。
        sent = json.loads(request_value.content)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert sent["model"] == "provider-model" and sent["stream"] is False
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(
            200,
            json={
                "id": "up-1",
                "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            },
            headers={
                "x-request-id": "provider-request",
                "set-cookie": "secret=1",
                "x-codex-primary-used-percent": "10",
                "anthropic-ratelimit-unified-5h-utilization": "0.2",
            },
        )

    # 调用 dispatch 获取 evidence，供后续业务分支继续处理。
    evidence = await upstream_with_transport(monkeypatch, handler).dispatch(command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.disposition is ConsumptionDisposition.USAGE_CONFIRMED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.normalization.normalized_quantities.input_tokens == 10
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.headers["x-request-id"] == "provider-request"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "set-cookie" not in evidence.headers
    # 核对 evidence.headers 满足 http_upstream_normalizes_usage_and_filters_response_headers 的预期契约
    assert "x-codex-primary-used-percent" not in evidence.headers
    # 核对 evidence.headers 满足 http_upstream_normalizes_usage_and_filters_response_headers 的预期契约
    assert "anthropic-ratelimit-unified-5h-utilization" not in evidence.headers


# 业务意图：验证 方法 test_http_upstream_classifies_connect_failure_and_oversized_response 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_http_upstream_classifies_connect_failure_and_oversized_response(monkeypatch) -> None:
    """验证 方法 test_http_upstream_classifies_connect_failure_and_oversized_response 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 connect_failure 所需的输入、状态或替身。
    def connect_failure(request_value: httpx.Request):
        """为测试场景构造 方法 connect_failure 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise httpx.ConnectError("offline", request=request_value)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UpstreamDispatchError) as captured:
        # 调用 dispatch 完成当前阶段的外部交互或状态处理。
        await upstream_with_transport(monkeypatch, connect_failure).dispatch(command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.disposition is ConsumptionDisposition.CONFIRMED_NO_USAGE
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.retryable

    # 业务意图：为测试场景构造 方法 oversized 所需的输入、状态或替身。
    def oversized(_request: httpx.Request):
        """为测试场景构造 方法 oversized 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, content=b"x" * 20)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UpstreamDispatchError, match="upstream_response_too_large"):
        # 调用 dispatch 完成当前阶段的外部交互或状态处理。
        await upstream_with_transport(monkeypatch, oversized, max_bytes=4).dispatch(command())


# 业务意图：验证 方法 test_http_upstream_never_treats_5xx_as_confirmed_no_usage 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (400, ConsumptionDisposition.CONFIRMED_NO_USAGE),
        (429, ConsumptionDisposition.CONFIRMED_NO_USAGE),
        (500, ConsumptionDisposition.POSSIBLY_CONSUMED),
        (503, ConsumptionDisposition.POSSIBLY_CONSUMED),
    ],
)
async def test_http_upstream_never_treats_5xx_as_confirmed_no_usage(monkeypatch, status_code, expected) -> None:
    """验证 方法 test_http_upstream_never_treats_5xx_as_confirmed_no_usage 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(_request: httpx.Request):
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(status_code, json={"error": "upstream failure"})

    # 调用 dispatch 获取 evidence，供后续业务分支继续处理。
    evidence = await upstream_with_transport(monkeypatch, handler).dispatch(command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.disposition is expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.retryable is (status_code == 429)


# 业务意图：封装测试场景使用的类型 _ChunkStream 状态、数据或协议替身。
class _ChunkStream(httpx.AsyncByteStream):
    """封装测试场景使用的类型 _ChunkStream 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, chunks):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.chunks，供后续业务分支继续处理。
        self.chunks = list(chunks)

    # 业务意图：为测试场景构造 方法 __aiter__ 所需的输入、状态或替身。
    async def __aiter__(self):
        """为测试场景构造 方法 __aiter__ 所需的输入、状态或替身。"""
        # 遍历 self.chunks，逐项执行当前集合的处理逻辑。
        for chunk in self.chunks:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield chunk


# 业务意图：验证 方法 test_live_http_stream_preserves_chunks_and_collects_usage 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("protocol", "chunks", "expected_total"),
    [
        (
            "openai_chat",
            [
                b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n',
                b'data: {"usage":{"prompt_tokens":2,"completion_tokens":1,"total_tokens":3}}\n\n',
                b"data: [DONE]\n\n",
            ],
            3,
        ),
        (
            "anthropic_messages",
            [
                b'data: {"type":"message_start","message":{"usage":{"input_tokens":2}}}\n\n',
                b'data: {"type":"message_delta","usage":{"output_tokens":2}}\n\n',
                b'data: {"type":"message_stop"}\n\n',
            ],
            4,
        ),
        (
            "openai_responses",
            [
                b'data: {"type":"response.output_text.delta","delta":"ok"}\n\n',
                b'data: {"type":"response.completed","response":{"usage":{"input_tokens":3,"output_tokens":2,"total_tokens":5}}}\n\n',
            ],
            5,
        ),
    ],
)
async def test_live_http_stream_preserves_chunks_and_collects_usage(
    monkeypatch, protocol, chunks, expected_total
) -> None:
    """验证 方法 test_live_http_stream_preserves_chunks_and_collects_usage 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 seen，作为当前流程的中间状态或输出数据。
    seen = {}

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(request_value: httpx.Request):
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 调用 loads 获取 seen['body']，供后续业务分支继续处理。
        seen["body"] = json.loads(request_value.content)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream", "x-request-id": "stream-request", "set-cookie": "secret=1"},
            stream=_ChunkStream(chunks),
        )

    # 调用 open_stream 获取 stream，供后续业务分支继续处理。
    stream = await upstream_with_transport(monkeypatch, handler).open_stream(command(protocol))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(stream, ProductionHttpByteStream)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [chunk async for chunk in stream.iter_bytes()] == chunks
    # 调用 evidence 获取 evidence，供后续业务分支继续处理。
    evidence = stream.evidence()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.disposition is ConsumptionDisposition.USAGE_CONFIRMED
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.normalization.normalized_quantities.total_tokens == expected_total
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence.upstream_request_id == "stream-request"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "set-cookie" not in evidence.headers
    # 保证内部不变量成立，避免无效状态继续传播。
    assert seen["body"]["stream"] is True
    # 根据 protocol == 'openai_chat' 选择对应业务分支。
    if protocol == "openai_chat":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert seen["body"]["stream_options"] == {"include_usage": True}
    # 调用 aclose 完成当前阶段的外部交互或状态处理。
    await stream.aclose()


# 业务意图：验证 方法 test_live_http_stream_classifies_http_error_before_relay 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (429, ConsumptionDisposition.CONFIRMED_NO_USAGE),
        (500, ConsumptionDisposition.POSSIBLY_CONSUMED),
        (503, ConsumptionDisposition.POSSIBLY_CONSUMED),
    ],
)
async def test_live_http_stream_classifies_http_error_before_relay(monkeypatch, status_code, expected) -> None:
    """验证 方法 test_live_http_stream_classifies_http_error_before_relay 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 handler 所需的输入、状态或替身。
    def handler(_request: httpx.Request):
        """为测试场景构造 方法 handler 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(status_code, json={"error": "failed"})

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(UpstreamDispatchError) as captured:
        # 调用 open_stream 完成当前阶段的外部交互或状态处理。
        await upstream_with_transport(monkeypatch, handler).open_stream(command())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.disposition is expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.retryable is (expected is ConsumptionDisposition.CONFIRMED_NO_USAGE)


# 验证 endpoint_change_after_admission_never_sends_current_credentials 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses"])
@pytest.mark.parametrize("account_override", [False, True])
async def test_endpoint_change_after_admission_never_sends_current_credentials(
    monkeypatch, streaming, protocol, account_override
):

    # 装配 replace 依赖，使 test_endpoint_change_after_admission_never_sends_current_credentials 使用标准接口完成其职责
    from dataclasses import replace

    # 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
    from app.domains.accounting.upstream_http import endpoint_identity

    # 为 endpoint_change_after_admission_never_sends_current_credentials 准备 seen 场景数据
    seen = []

    # 定义函数 handler，接收 request
    def handler(request):
        # 通过 seen.append 维护 handler 的阶段集合，使后续成员处理基于最新状态
        seen.append(request)
        # 将 httpx.Response 交还调用方，作为 handler 的处理结果
        return httpx.Response(200, json={})

    # 为 endpoint_change_after_admission_never_sends_current_credentials 准备 adapter 场景数据
    adapter = upstream_with_transport(monkeypatch, handler)
    # 为 endpoint_change_after_admission_never_sends_current_credentials 准备 admitted 场景数据
    admitted = replace(command(protocol), endpoint_identity=endpoint_identity("https://api.openai.com/v1", protocol))
    # 为 endpoint_change_after_admission_never_sends_current_credentials 准备 (provider, account, _, _, _) 场景数据
    provider, account, _, _, _ = await adapter._load_binding(admitted)
    # 为 endpoint_change_after_admission_never_sends_current_credentials 准备 provider.api_base_url 场景数据
    provider.api_base_url = "https://api.openai.com/v1" if account_override else "https://opaque-proxy.example/v1"
    # 为 endpoint_change_after_admission_never_sends_current_credentials 准备 account.base_url 场景数据
    account.base_url = "https://opaque-proxy.example/v1" if account_override else None
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 endpoint_change_after_admission_never_sends_current_credentials 通过
    with pytest.raises(UpstreamDispatchError, match="attempt_binding_unavailable") as error:
        # 依据 streaming 区分处理路径，保证 test_endpoint_change_after_admission_never_sends_current_credentials 只执行适用分支
        if streaming:
            # 等待 adapter.open_stream 完成 test_endpoint_change_after_admission_never_sends_current_credentials 此阶段的边界操作
            await adapter.open_stream(admitted)
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 等待 adapter.dispatch 完成 test_endpoint_change_after_admission_never_sends_current_credentials 此阶段的边界操作
            await adapter.dispatch(admitted)
    # 核对 error.value.disposition、ConsumptionDisposition.CONFIRMED_NO_USAGE 满足 endpoint_change_after_admission_never_sen…
    assert error.value.disposition is ConsumptionDisposition.CONFIRMED_NO_USAGE
    # 核对 error.value.retryable 满足 endpoint_change_after_admission_never_sends_current_credentials 的预期契约
    assert error.value.retryable is True
    # 核对 seen 满足 endpoint_change_after_admission_never_sends_current_credentials 的预期契约
    assert seen == []
    # 完成 adapter._client.aclose 的资源收尾，避免 test_endpoint_change_after_admission_never_sends_current_credentials 结束后继续占用该资源
    await adapter._client.aclose()


# 验证 unchanged_frozen_endpoint_sends_once 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("streaming", [False, True])
async def test_unchanged_frozen_endpoint_sends_once(monkeypatch, streaming):

    # 装配 replace 依赖，使 test_unchanged_frozen_endpoint_sends_once 使用标准接口完成其职责
    from dataclasses import replace

    # 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
    from app.domains.accounting.upstream_http import endpoint_identity

    # 为 unchanged_frozen_endpoint_sends_once 准备 seen 场景数据
    seen = []

    # 定义函数 handler，接收 request
    def handler(request):
        # 通过 seen.append 维护 handler 的阶段集合，使后续成员处理基于最新状态
        seen.append(request)
        # 将 httpx.Response 交还调用方，作为 handler 的处理结果
        if streaming:
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=b"data: [DONE]\n\n")
        return httpx.Response(200, json={"usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    # 为 unchanged_frozen_endpoint_sends_once 准备 adapter 场景数据
    adapter = upstream_with_transport(monkeypatch, handler)
    # 为 unchanged_frozen_endpoint_sends_once 准备 admitted 场景数据
    admitted = replace(command(), endpoint_identity=endpoint_identity("https://api.example.test", "openai_chat"))
    # 依据 streaming 区分处理路径，保证 test_unchanged_frozen_endpoint_sends_once 只执行适用分支
    if streaming:
        # 为 unchanged_frozen_endpoint_sends_once 准备 stream 场景数据
        stream = await adapter.open_stream(admitted)
        # 完成 stream.aclose 的资源收尾，避免 test_unchanged_frozen_endpoint_sends_once 结束后继续占用该资源
        await stream.aclose()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 adapter.dispatch 完成 test_unchanged_frozen_endpoint_sends_once 此阶段的边界操作
        await adapter.dispatch(admitted)
    # 核对 len、seen 满足 unchanged_frozen_endpoint_sends_once 的预期契约
    assert len(seen) == 1
    # 完成 adapter._client.aclose 的资源收尾，避免 test_unchanged_frozen_endpoint_sends_once 结束后继续占用该资源
    await adapter._client.aclose()
