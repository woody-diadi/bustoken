"""Loopback HTTP cache tests: production adapter and state machine, no business DB."""

# 装配 replace 依赖，使 test_cache_ab_gateway 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime 依赖，使 test_cache_ab_gateway 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_cache_ab_gateway 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.client_context，避免在本模块复制其规则
from app.domains.accounting.client_context import conversation_key_hash

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayOrchestrator

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateMachine

# 复用真实实现 test.support.prompt_cache_upstream，避免在本模块复制其规则
from test.support.prompt_cache_upstream import PromptCacheProvider, loopback_provider

# 复用真实实现 test.unit.test_gateway_state_machine，避免在本模块复制其规则
from test.unit.test_gateway_state_machine import _admission, _admitted

# 复用真实实现 tools.cache_ab_probe，避免在本模块复制其规则
from tools.cache_ab_probe import PROTOCOLS, ProbeAdapter, command, observe, payload


# 定义函数 provider，封装此处处理步骤
@pytest.fixture
def provider():
    # 为 provider 准备 upstream 场景数据
    upstream = PromptCacheProvider(domains={"account-1": "one", "account-2": "two", "account-3": "one"})
    # 把资源使用限定在 loopback_provider(upstream) 内，退出时交还上下文管理器收尾
    with loopback_provider(upstream) as origin:
        # 向调用方逐项交付 (upstream, origin)
        yield upstream, origin


# 验证 real_http_cache_cold_warm_shared_and_independent_domains 场景，使用独立测试输入和断言
@pytest.mark.parametrize("protocol", PROTOCOLS)
@pytest.mark.parametrize("stream", [False, True])
async def test_real_http_cache_cold_warm_shared_and_independent_domains(provider, protocol, stream):
    # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 (upstream, origin) 场景数据
    upstream, origin = provider
    # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(trust_env=False) as client:
        # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 adapter 场景数据
        adapter = ProbeAdapter(origin, client)
        # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 body 场景数据
        body = payload(protocol, "symmetric-prefix", stream=stream)
        # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 cold 场景数据
        cold = await observe(client, adapter, origin, protocol, body, arm="B", account=1)
        # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 warm 场景数据
        warm = await observe(client, adapter, origin, protocol, body, arm="B", account=1)
        # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 shared 场景数据
        shared = await observe(client, adapter, origin, protocol, body, arm="C", account=3)
        # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 independent 场景数据
        independent = await observe(client, adapter, origin, protocol, body, arm="C", account=2)
    # 核对 cold、independent 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
    assert cold["read_ratio"] == independent["read_ratio"] == 0
    # 核对 warm、shared 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
    assert warm["read_ratio"] == shared["read_ratio"] == .75
    # 核对 cold、warm 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
    assert cold["total_input_tokens"] == warm["total_input_tokens"] == 128
    # 核对 stream、warm 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
    assert warm["ttft_ms"] is not None if stream else warm["ttft_ms"] is None
    # 为 real_http_cache_cold_warm_shared_and_independent_domains 准备 sent 场景数据
    sent = upstream.seen[0]["body"]
    # 依据 protocol 区分处理路径，保证 test_real_http_cache_cold_warm_shared_and_independent_domains 只执行适用分支
    if protocol == "anthropic_messages":
        # 核对 sent、body 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
        assert sent["system"] == body["system"]
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 核对 sent、body 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
        assert sent["prompt_cache_key"] == body["prompt_cache_key"]
        # 核对 sent、body 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
        assert sent["prompt_cache_retention"] == body["prompt_cache_retention"]
    # 核对 upstream.seen[索引][索引].keys、upstream.seen 满足 real_http_cache_cold_warm_shared_and_independent_domains 的预期契约
    assert not ({"openai-organization", "openai-project", "cookie"} & upstream.seen[0]["headers"].keys())


# 验证 unknown_evidence_never_becomes_zero_miss 场景，使用独立测试输入和断言
@pytest.mark.parametrize("protocol", PROTOCOLS)
@pytest.mark.parametrize("stream,mode", [(False, "missing_cache"), (True, "missing_cache"), (False, "missing_usage"), (True, "missing_usage"), (True, "disconnect")])
async def test_unknown_evidence_never_becomes_zero_miss(provider, protocol, stream, mode):
    # 为 unknown_evidence_never_becomes_zero_miss 准备 (_, origin) 场景数据
    _, origin = provider
    # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(trust_env=False) as client:
        # 保留 result 的实际执行结果，供 unknown_evidence_never_becomes_zero_miss 核对行为
        result = await observe(client, ProbeAdapter(origin, client), origin, protocol,
                               payload(protocol, "prefix", stream=stream, mode=mode), arm="B", account=1)
    # 核对 result 满足 unknown_evidence_never_becomes_zero_miss 的预期契约
    assert result["status"] == "unknown"
    # 核对 result 满足 unknown_evidence_never_becomes_zero_miss 的预期契约
    assert result["read_ratio"] is result["cache_read_tokens"] is None


# 验证 failure_then_other_domain_is_cold 场景，使用独立测试输入和断言
async def test_failure_then_other_domain_is_cold(provider):
    # 为 failure_then_other_domain_is_cold 准备 (_, origin) 场景数据
    _, origin = provider
    # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(trust_env=False) as client:
        # 为 failure_then_other_domain_is_cold 准备 adapter 场景数据
        adapter = ProbeAdapter(origin, client)
        # 为 failure_then_other_domain_is_cold 准备 body 场景数据
        body = payload("openai_chat", "prefix")
        # 等待 adapter.dispatch 完成 test_failure_then_other_domain_is_cold 此阶段的边界操作
        await adapter.dispatch(command("openai_chat", body))
        # 为 failure_then_other_domain_is_cold 准备 failure 场景数据
        failure = await adapter.dispatch(command("openai_chat", payload("openai_chat", "prefix", mode="fail")))
        # 核对 failure.retryable、failure.status_code 满足 failure_then_other_domain_is_cold 的预期契约
        assert failure.status_code == 503 and not failure.retryable
        # 保留 result 的实际执行结果，供 failure_then_other_domain_is_cold 核对行为
        result = await observe(client, adapter, origin, "openai_chat", body, arm="C", account=2)
    # 核对 result 满足 failure_then_other_domain_is_cold 的预期契约
    assert result["read_ratio"] == 0


# 验证 response_id_is_account_owned_even_when_keys_share_cache 场景，使用独立测试输入和断言
async def test_response_id_is_account_owned_even_when_keys_share_cache(provider):
    # 为 response_id_is_account_owned_even_when_keys_share_cache 准备 (_, origin) 场景数据
    _, origin = provider
    # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(trust_env=False) as client:
        # 为 response_id_is_account_owned_even_when_keys_share_cache 准备 adapter 场景数据
        adapter = ProbeAdapter(origin, client)
        # 为 response_id_is_account_owned_even_when_keys_share_cache 准备 body 场景数据
        body = payload("openai_responses", "prefix")
        # 为 response_id_is_account_owned_even_when_keys_share_cache 准备 first 场景数据
        first = await adapter.dispatch(command("openai_responses", body))
        # 为 response_id_is_account_owned_even_when_keys_share_cache 准备 continuation 场景数据
        continuation = {**body, "previous_response_id": first.payload["id"]}
        # 等待 adapter.dispatch 完成 test_response_id_is_account_owned_even_when_keys_share_cache 此阶段的边界操作
        await adapter.dispatch(command("openai_responses", continuation))
        # 为 response_id_is_account_owned_even_when_keys_share_cache 准备 failed 场景数据
        failed = await adapter.dispatch(command("openai_responses", continuation, account=3))
        # 核对 failed.status_code、failed.retryable 满足 response_id_is_account_owned_even_when_keys_share_cache 的预期契约
        assert failed.status_code == 400 and not failed.retryable


# 验证 stable_explicit_affinity_and_history_truncation_are_distinct 场景，使用独立测试输入和断言
def test_stable_explicit_affinity_and_history_truncation_are_distinct():
    # 为 stable_explicit_affinity_and_history_truncation_are_distinct 准备 kwargs 场景数据
    kwargs = {"enterprise_id": 7, "access_key_id": 11, "protocol": "openai_chat", "model_id": 8}
    # 为 stable_explicit_affinity_and_history_truncation_are_distinct 准备 full 场景数据
    full = {"messages": [{"role": "user", "content": "first"}, {"role": "user", "content": "next"}]}
    # 为 stable_explicit_affinity_and_history_truncation_are_distinct 准备 truncated 场景数据
    truncated = {"messages": full["messages"][1:]}
    # 核对 conversation_key_hash、full、truncated、kwargs 满足 stable_explicit_affinity_and_history_truncation_are_distinct 的预…
    assert conversation_key_hash(full, **kwargs) != conversation_key_hash(truncated, **kwargs)
    # 核对 conversation_key_hash、full、kwargs、truncated 满足 stable_explicit_affinity_and_history_truncation_are_distinct 的预…
    assert conversation_key_hash({**full, "prompt_cache_key": "stable"}, **kwargs) == conversation_key_hash({**truncated, "prompt_cache_key": "stable"}, **kwargs)
    # 核对 conversation_key_hash、full、kwargs 满足 stable_explicit_affinity_and_history_truncation_are_distinct 的预期契约
    assert conversation_key_hash(full, **kwargs) != conversation_key_hash(full, **{**kwargs, "access_key_id": 12})


@pytest.mark.parametrize("protocol", PROTOCOLS)
async def test_orchestrator_state_machine_http_and_idempotent_replay(provider, protocol):
    """Real orchestrator/state machine/HTTP; only admission and persistence are in-memory."""
    # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 (upstream, origin) 场景数据
    upstream, origin = provider
    # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 body 场景数据
    body = payload(protocol, "replayed-prefix")
    # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(trust_env=False) as client:
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 lifecycle 场景数据
        lifecycle = FakeGatewayLifecycle()
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 machine 场景数据
        machine = GatewayStateMachine(lifecycle, ProbeAdapter(origin, client))
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 base 场景数据
        base = _admission(body=body)
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 admission 场景数据
        admission = replace(base, protocol=protocol, identity=replace(base.identity, client_type=protocol),
                            received_at=datetime.now(UTC))
        # 定义异步函数 admit，封装此处处理步骤
        async def admit(**_):
            # 将 admission 交还调用方，作为 admit 的处理结果
            return _admitted(admission, body)
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 gateway 场景数据
        gateway = GatewayOrchestrator({"gateway_admission": admit, "gateway_state_machine": machine})
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 args 场景数据
        args = {"raw_key": "offline-test", "body": body, "protocol": protocol, "idempotency_key": "same", "client_ip": "127.0.0.1"}
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 first 场景数据
        first = await gateway.handle_non_stream(**args)
        # 为 orchestrator_state_machine_http_and_idempotent_replay 准备 replay 场景数据
        replay = await gateway.handle_non_stream(**args)
    # 核对 first.data、replay.data 满足 orchestrator_state_machine_http_and_idempotent_replay 的预期契约
    assert first.data == replay.data
    # 核对 len、upstream.seen 满足 orchestrator_state_machine_http_and_idempotent_replay 的预期契约
    assert len(upstream.seen) == 1
    # 核对 len、lifecycle.usage_amounts 满足 orchestrator_state_machine_http_and_idempotent_replay 的预期契约
    assert len(lifecycle.usage_amounts) == 1


# 验证 mid_body_tcp_disconnect_never_exposes_terminal_evidence 场景，使用独立测试输入和断言
@pytest.mark.parametrize("protocol", PROTOCOLS)
async def test_mid_body_tcp_disconnect_never_exposes_terminal_evidence(provider, protocol):
    # 为 mid_body_tcp_disconnect_never_exposes_terminal_evidence 准备 (_, origin) 场景数据
    _, origin = provider
    # 把资源使用限定在 httpx.AsyncClient(trust_env=False) 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(trust_env=False) as client:
        # 为 mid_body_tcp_disconnect_never_exposes_terminal_evidence 准备 adapter 场景数据
        adapter = ProbeAdapter(origin, client)
        # 为 mid_body_tcp_disconnect_never_exposes_terminal_evidence 准备 stream 场景数据
        stream = await adapter.open_stream(command(protocol, payload(protocol, "prefix", stream=True, mode="wire_disconnect")))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 mid_body_tcp_disconnect_never_exposes_terminal_evidence 通过
            with pytest.raises(httpx.RemoteProtocolError):
                # 逐轮处理 stream.iter_bytes，使 test_mid_body_tcp_disconnect_never_exposes_terminal_evidence 按声明的范围推进
                async for _ in stream.iter_bytes():
                    # 此分支无需额外操作，保留合法的空语句体
                    pass
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 mid_body_tcp_disconnect_never_exposes_terminal_evidence 通过
            with pytest.raises(RuntimeError, match="before completion"):
                # 调用 stream.evidence 完成 test_mid_body_tcp_disconnect_never_exposes_terminal_evidence 此阶段的边界操作
                stream.evidence()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 stream.aclose 的资源收尾，避免 test_mid_body_tcp_disconnect_never_exposes_terminal_evidence 结束后继续占用该资源
            await stream.aclose()
