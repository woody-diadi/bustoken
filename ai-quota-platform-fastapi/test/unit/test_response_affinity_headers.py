"""Strict continuation and capability headers cannot become cross-account fallback or credential forwarding."""

# 装配 replace 依赖，使 test_response_affinity_headers 使用标准接口完成其职责
from dataclasses import replace

# 装配 SimpleNamespace 依赖，使 test_response_affinity_headers 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_response_affinity_headers 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_response_affinity_headers 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_production

# 复用真实实现 app.domains.accounting.client_context，避免在本模块复制其规则
from app.domains.accounting.client_context import client_capability_headers, forwarding_context

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError

# 复用真实实现 app.domains.accounting.protocol_headers，避免在本模块复制其规则
from app.domains.accounting.protocol_headers import (
    frozen_protocol_headers,
    outbound_protocol_headers,
    validate_protocol_headers,
)

# 复用真实实现 app.domains.accounting.response_affinity，避免在本模块复制其规则
from app.domains.accounting.response_affinity import continuation_route, response_id

# 复用真实实现 test.unit.test_be08_gateway_adapters，避免在本模块复制其规则
from test.unit.test_be08_gateway_adapters import command

# 复用真实实现 test.unit.test_be08_gateway_production_lifecycle，避免在本模块复制其规则
from test.unit.test_be08_gateway_production_lifecycle import NOW, _lifecycle

# 复用真实实现 test.unit.test_gateway_stickiness，避免在本模块复制其规则
from test.unit.test_gateway_stickiness import selection_fixture


# 验证 capabilities_default_closed_and_no_arbitrary_names 场景，使用独立测试输入和断言
def test_capabilities_default_closed_and_no_arbitrary_names():
    # 核对 outbound_protocol_headers 满足 capabilities_default_closed_and_no_arbitrary_names 的预期契约
    assert outbound_protocol_headers(None, {}, protocol="openai_responses", session_digest=None) == {}
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 capabilities_default_closed_and_no_arbitrary_names 通过
    with pytest.raises(ValueError, match="not_allowed"):
        # 调用 outbound_protocol_headers 完成 test_capabilities_default_closed_and_no_arbitrary_names 此阶段的边界操作
        outbound_protocol_headers({}, {"openai-beta": "responses=v1"}, protocol="openai_responses", session_digest=None)
    # 逐轮处理 此处限定的输入，使 test_capabilities_default_closed_and_no_arbitrary_names 按声明的范围推进
    for invalid in (
        {"authorization": ["secret"]},
        {"session": 1},
        {"openai_beta": ["a\r\nx:1"]},
        {"openai_beta": ["a"] * 17},
    ):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 capabilities_default_closed_and_no_arbitrary_names 通过
        with pytest.raises(ValueError):
            # 调用 validate_protocol_headers 完成 test_capabilities_default_closed_and_no_arbitrary_names 此阶段的边界操作
            validate_protocol_headers(invalid)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 capabilities_default_closed_and_no_arbitrary_names 通过
    with pytest.raises(ValueError):
        # 调用 replace 完成 test_capabilities_default_closed_and_no_arbitrary_names 此阶段的边界操作
        replace(command(), protocol_headers={"authorization": "forbidden"})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 capabilities_default_closed_and_no_arbitrary_names 通过
    with pytest.raises(ValueError):
        # 调用 frozen_protocol_headers 完成 test_capabilities_default_closed_and_no_arbitrary_names 此阶段的边界操作
        frozen_protocol_headers({"protocol_headers": {"session_id": "raw-customer-id"}})


# 验证 headers_are_explicit_bounded_and_frozen_after_context_teardown 场景，使用独立测试输入和断言
def test_headers_are_explicit_bounded_and_frozen_after_context_teardown():
    # 把资源使用限定在 forwarding_context({'openai-beta': 'responses=v1'… 内，退出时交还上下文管理器收尾
    with forwarding_context({"openai-beta": "responses=v1", "authorization": "not-forwarded"}):
        # 为 headers_are_explicit_bounded_and_frozen_after_context_teardown 准备 requested 场景数据
        requested = client_capability_headers()
    # 核对 client_capability_headers 满足 headers_are_explicit_bounded_and_frozen_after_context_teardown 的预期契约
    assert client_capability_headers() == {}
    # 为 headers_are_explicit_bounded_and_frozen_after_context_teardown 准备 headers 场景数据
    headers = outbound_protocol_headers(
        {"openai_beta": ["responses=v1"], "session": True, "conversation": True},
        requested,
        protocol="openai_responses",
        session_digest="a" * 64,
    )
    # 核对 headers 满足 headers_are_explicit_bounded_and_frozen_after_context_teardown 的预期契约
    assert headers == {
        "openai-beta": "responses=v1",
        "session_id": "bustoken-" + "a" * 64,
        "conversation_id": "bustoken-" + "a" * 64,
    }
    # 核对 headers、frozen_protocol_headers 满足 headers_are_explicit_bounded_and_frozen_after_context_teardown 的预期契约
    assert frozen_protocol_headers({"protocol_headers": headers}) == headers
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 headers_are_explicit_bounded_and_frozen_after_context_teardown 通过
    with forwarding_context({"openai-beta": "a\r\nCookie:x"}), pytest.raises(ValueError):
        # 调用 client_capability_headers 完成 test_headers_are_explicit_bounded_and_frozen_after_context_teardown 此阶段的边界操作
        client_capability_headers()


# 验证 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("disable,used", [(False, ()), (True, ()), (False, (6,))])
async def test_continuation_dominates_sticky_but_cannot_bypass_health_or_retry(monkeypatch, disable, used):
    # 为 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 准备 (gateway, accounts, sessions) 场景数据
    gateway, accounts, sessions = selection_fixture()
    # 保留 gateway.routing_candidate_snapshot['response_continuat… 的实际执行结果，供 continuation_dominates_sticky_but_cannot_byp…
    gateway.routing_candidate_snapshot["response_continuation"] = {
        "provider_id": 2,
        "provider_account_id": 6,
        "provider_model_id": 4,
    }
    # 为 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway_production, "load_sticky_account_id", AsyncMock(return_value=3))
    # 为 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 准备 accounts[6].manual_status 场景数据
    accounts[6].manual_status = "disabled" if disable else "enabled"
    # 依据 disable、used 区分处理路径，保证 test_continuation_dominates_sticky_but_cannot_bypass_health_or_retry 只执行适用分支
    if disable or used:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 通过
        with pytest.raises(GatewayStateError, match="response_route_unavailable"):
            # 等待 _lifecycle(…)._select_candidate 完成 test_continuation_dominates_sticky_but_cannot_bypass_health_or_retr…
            await _lifecycle()._select_candidate(sessions(used), gateway, 2, at=NOW)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 准备 diagnostic 场景数据
        diagnostic = {}
        # 保留 result 的实际执行结果，供 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 核对行为
        result = await _lifecycle()._select_candidate(sessions(), gateway, 1, at=NOW, diagnostic=diagnostic)
        # 核对 result 满足 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 的预期契约
        assert result["provider_account_id"] == 6
        # 核对 diagnostic 满足 continuation_dominates_sticky_but_cannot_bypass_health_or_retry 的预期契约
        assert diagnostic["reason"] == "response_continuation"


# 验证 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_lookup_is_scoped_rejects_collisions_and_historical_missing_binding():
    # 为 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 准备 seen 场景数据
    seen = []
    # 为 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 准备 rows 场景数据
    rows = []

    # 定义异步函数 execute，接收 statement
    async def execute(statement):
        # 通过 seen.append 维护 execute 的阶段集合，使后续成员处理基于最新状态
        seen.append(str(statement))
        # 将 SimpleNamespace、rows 交还调用方，作为 execute 的处理结果
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows))

    # 为 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 准备 db 场景数据
    db = SimpleNamespace(execute=execute)
    # 为 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 准备 kwargs 场景数据
    kwargs = dict(enterprise_id=1, access_key_id=40, previous_response_id="resp_case")
    # 核对 continuation_route、db、kwargs 满足 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的预期契约
    assert await continuation_route(db, **kwargs) is None
    # 核对 seen 满足 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的预期契约
    assert "gateway_requests.access_key_id" in seen[0] and "provider_attempts.enterprise_id" in seen[0]
    # 为 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 准备 item 场景数据
    item = SimpleNamespace(provider_id=2, account_id=3, provider_model_id=4, served_collection_id=5, pricing_snapshot={})
    # 通过 rows.append 维护 test_lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的阶段集合，使后续成员处理基于最新状态
    rows.append(item)
    # 核对 continuation_route、db、kwargs 满足 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的预期契约
    assert await continuation_route(db, **kwargs) is None
    # 为 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 准备 item.pricing_snapshot 场景数据
    item.pricing_snapshot = {"endpoint_identity": "e", "credential_identity": "c", "upstream_model_name": "m"}
    # 核对 continuation_route、db、kwargs 满足 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的预期契约
    assert (await continuation_route(db, **kwargs))["provider_account_id"] == 3
    # 通过 rows.append 维护 test_lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的阶段集合，使后续成员处理基于最新状态
    rows.append(item)
    # 核对 continuation_route、db、kwargs 满足 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的预期契约
    assert await continuation_route(db, **kwargs) is None
    # 核对 response_id 满足 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的预期契约
    assert response_id("resp_A") == "resp_A"
    # 核对 response_id 满足 lookup_is_scoped_rejects_collisions_and_historical_missing_binding 的预期契约
    assert response_id("a\n") is None


# 验证 private_diagnostics_scope_and_static_prefix_semantics 场景，使用独立测试输入和断言
def test_private_diagnostics_scope_and_static_prefix_semantics():

    # 装配 SimpleNamespace 依赖，使 test_private_diagnostics_scope_and_static_prefix_semantics 使用标准接口完成其职责
    from types import SimpleNamespace

    # 复用真实实现 app.domains.accounting.cache_observation，避免在本模块复制其规则
    from app.domains.accounting.cache_observation import prefix_fingerprint, routing_diagnostics
    # 为 private_diagnostics_scope_and_static_prefix_semantics 准备 body 场景数据
    body = {"instructions": "private system", "input": "changing user text"}
    # 为 private_diagnostics_scope_and_static_prefix_semantics 准备 scope 场景数据
    scope = dict(enterprise_id=7, access_key_id=11, protocol="openai_responses")
    # 为 private_diagnostics_scope_and_static_prefix_semantics 准备 digest 场景数据
    digest = prefix_fingerprint(body, **scope)
    # 核对 digest、prefix_fingerprint、body、scope 满足 private_diagnostics_scope_and_static_prefix_semantics 的预期契约
    assert digest == prefix_fingerprint({**body, "input": "other tail"}, **scope)
    # 核对 digest、prefix_fingerprint、body、scope 满足 private_diagnostics_scope_and_static_prefix_semantics 的预期契约
    assert digest != prefix_fingerprint(body, **{**scope, "access_key_id": 12})
    # 为 private_diagnostics_scope_and_static_prefix_semantics 准备 attempt 场景数据
    attempt = SimpleNamespace(attempt_no=1, account_id=22, pricing_snapshot={
        "routing_diagnostic": {"reason": "affinity_retained", "selection_ms": 1.5},
        "cache_timing": {"ttft_ms": 12.0}})
    # 为 private_diagnostics_scope_and_static_prefix_semantics 准备 row 场景数据
    row = routing_diagnostics([attempt], request_snapshot={"prefix_hmac": digest, "sticky_key_hash": "private"}, enterprise_id=7)[0]
    # 核对 digest、row 满足 private_diagnostics_scope_and_static_prefix_semantics 的预期契约
    assert row["prefix_hmac"] == digest and row["session_hmac"] is None
    # 核对 row 满足 private_diagnostics_scope_and_static_prefix_semantics 的预期契约
    assert row["ttft_ms"] == 12 and row["selection_ms"] == 1.5
    # 核对 row、routing_diagnostics、attempt 满足 private_diagnostics_scope_and_static_prefix_semantics 的预期契约
    assert row["account_group_hmac"] != routing_diagnostics([attempt], request_snapshot={}, enterprise_id=8)[0]["account_group_hmac"]
    # 核对 str、row 满足 private_diagnostics_scope_and_static_prefix_semantics 的预期契约
    assert "private" not in str(row)


# 验证 first_content_time_ignores_usage_and_role_and_keeps_first 场景，使用独立测试输入和断言
@pytest.mark.parametrize("protocol,event", [
    ("openai_chat", {"choices": [{"delta": {"content": "x"}}]}),
    ("openai_responses", {"type": "response.function_call_arguments.delta", "delta": "{}"}),
    ("anthropic_messages", {"type": "content_block_delta", "delta": {"text": "x"}}),
])
def test_first_content_time_ignores_usage_and_role_and_keeps_first(monkeypatch, protocol, event):

    # 装配 json 依赖，使 test_first_content_time_ignores_usage_and_role_and_keeps_first 使用标准接口完成其职责
    import json

    # 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
    import app.domains.accounting.gateway as gateway

    # 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
    from app.domains.accounting.gateway import StreamUsageAccumulator
    # 为 first_content_time_ignores_usage_and_role_and_keeps_first 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway.time, "perf_counter", lambda: 12.5)
    # 为 first_content_time_ignores_usage_and_role_and_keeps_first 准备 accumulator 场景数据
    accumulator = StreamUsageAccumulator(protocol)
    # 定义函数 feed，接收 data
    def feed(data):
        # 调用 accumulator.feed 完成 feed 此阶段的边界操作
        accumulator.feed(("data: " + json.dumps(data) + "\n\n").encode())
    # 调用 feed 完成 test_first_content_time_ignores_usage_and_role_and_keeps_first 此阶段的边界操作
    feed({"choices": [{"delta": {"role": "assistant"}}], "usage": {}})
    # 核对 accumulator.first_content_at 满足 first_content_time_ignores_usage_and_role_and_keeps_first 的预期契约
    assert accumulator.first_content_at is None
    # 调用 feed 完成 test_first_content_time_ignores_usage_and_role_and_keeps_first 此阶段的边界操作
    feed(event)
    # 核对 accumulator.first_content_at 满足 first_content_time_ignores_usage_and_role_and_keeps_first 的预期契约
    assert accumulator.first_content_at == 12.5
    # 为 first_content_time_ignores_usage_and_role_and_keeps_first 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gateway.time, "perf_counter", lambda: 90.0)
    # 调用 feed 完成 test_first_content_time_ignores_usage_and_role_and_keeps_first 此阶段的边界操作
    feed(event)
    # 核对 accumulator.first_content_at 满足 first_content_time_ignores_usage_and_role_and_keeps_first 的预期契约
    assert accumulator.first_content_at == 12.5


# 验证 write_presence_is_native_not_normalized_default 场景，使用独立测试输入和断言
def test_write_presence_is_native_not_normalized_default():

    # 复用真实实现 app.domains.accounting.cache_observation，避免在本模块复制其规则
    from app.domains.accounting.cache_observation import cache_observation
    # 为 write_presence_is_native_not_normalized_default 准备 raw 场景数据
    raw = {"protocol": "anthropic_messages", "provider_usage": {"input_tokens": 10, "cache_read_input_tokens": 0}, "raw_cache_creation_tokens": 0}
    # 为 write_presence_is_native_not_normalized_default 准备 absent 场景数据
    absent = cache_observation(raw, quality="exact")
    # 核对 absent 满足 write_presence_is_native_not_normalized_default 的预期契约
    assert absent["cache_write_field_present"] is False and absent["cache_write_tokens"] is None
    # 为 write_presence_is_native_not_normalized_default 准备 raw['provider_usage']['cache_creation_input_tokens'] 场景数据
    raw["provider_usage"]["cache_creation_input_tokens"] = 0
    # 为 write_presence_is_native_not_normalized_default 准备 reported 场景数据
    reported = cache_observation(raw, quality="exact")
    # 核对 reported 满足 write_presence_is_native_not_normalized_default 的预期契约
    assert reported["cache_write_field_present"] is True and reported["cache_write_tokens"] == 0
    # 核对 cache_observation、raw 满足 write_presence_is_native_not_normalized_default 的预期契约
    assert cache_observation(raw, quality="exact", complete=False)["cache_write_tokens"] is None
    # 核对 cache_observation 满足 write_presence_is_native_not_normalized_default 的预期契约
    assert cache_observation({}, quality="exact")["cache_write_field_present"] is None


# 验证 credential_identity_uses_epoch_selectors_not_secret_material 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_credential_identity_uses_epoch_selectors_not_secret_material():

    # 复用真实实现 app.domains.accounting.response_affinity，避免在本模块复制其规则
    from app.domains.accounting.response_affinity import credential_identity
    # 为 credential_identity_uses_epoch_selectors_not_secret_material 准备 statements 场景数据
    statements = []
    # 为 credential_identity_uses_epoch_selectors_not_secret_material 准备 epoch 场景数据
    epoch = [1, 2, 3, 4, 5]
    # 定义异步函数 execute，接收 statement
    async def execute(statement):
        # 通过 statements.append 维护 execute 的阶段集合，使后续成员处理基于最新状态
        statements.append(str(statement))
        # 将 SimpleNamespace、tuple、epoch 交还调用方，作为 execute 的处理结果
        return SimpleNamespace(one_or_none=lambda: tuple(epoch))
    # 为 credential_identity_uses_epoch_selectors_not_secret_material 准备 session 场景数据
    session = SimpleNamespace(execute=execute)
    # 为 credential_identity_uses_epoch_selectors_not_secret_material 准备 account 场景数据
    account = SimpleNamespace(auth_scheme="api_key", credential_id=1, scope_key="enterprise:7")
    # 为 credential_identity_uses_epoch_selectors_not_secret_material 准备 first 场景数据
    first = await credential_identity(session, account)
    # 核对 len、first 满足 credential_identity_uses_epoch_selectors_not_secret_material 的预期契约
    assert len(first) == 64
    # 推进 epoch[3] 的累计状态，让后续判定包含本轮处理结果
    epoch[3] += 1
    # 核对 first、credential_identity、session、account 满足 credential_identity_uses_epoch_selectors_not_secret_material 的预期契约
    assert first != await credential_identity(session, account)
    # 核对 statements 满足 credential_identity_uses_epoch_selectors_not_secret_material 的预期契约
    assert "secret_envelope_id = credential_secret_envelopes.id" in statements[0]
    # 核对 all、token、statements 满足 credential_identity_uses_epoch_selectors_not_secret_material 的预期契约
    assert all(token not in statements[0] for token in ("ciphertext", "nonce", "encrypted_payload"))
    # 核对 credential_identity、session、SimpleNamespace 满足 credential_identity_uses_epoch_selectors_not_secret_material 的预…
    assert await credential_identity(session, SimpleNamespace(auth_scheme="none")) == "none"
    # 核对 credential_identity、session、SimpleNamespace 满足 credential_identity_uses_epoch_selectors_not_secret_material 的预…
    assert await credential_identity(session, SimpleNamespace(auth_scheme="oauth")) is None


@pytest.mark.asyncio
async def test_batch_credential_identity_rejects_duplicate_selector_evidence() -> None:
    """Ambiguous stored versions must fail closed instead of choosing the last row."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.exc import MultipleResultsFound

    # 复用真实实现 app.domains.accounting.response_affinity，避免在本模块复制其规则
    from app.domains.accounting.response_affinity import credential_identities

    # 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import ProviderAccount

    # Model an impossible/corrupt join result without weakening real database constraints.
    rows = [("enterprise:7", 1, 2, 3, 4, 5), ("enterprise:7", 1, 2, 3, 9, 5)]
    # 为 batch_credential_identity_rejects_duplicate_selector_evidence 准备 session 场景数据
    session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(all=lambda: rows)))
    # 为 batch_credential_identity_rejects_duplicate_selector_evidence 准备 account 场景数据
    account = ProviderAccount(id=1, auth_scheme="api_key", credential_id=1, scope_key="enterprise:7")
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 batch_credential_identity_rejects_duplicate_selector_evidence 通过
    with pytest.raises(MultipleResultsFound, match="ambiguous credential identity"):
        # 等待 credential_identities 完成 test_batch_credential_identity_rejects_duplicate_selector_evidence 此阶段的边界操作
        await credential_identities(session, [account])
    # 核对 batch_credential_identity_rejects_duplicate_selector_evidence 的调用或失败契约，防止仅返回成功而漏验副作用
    session.execute.assert_awaited_once()
