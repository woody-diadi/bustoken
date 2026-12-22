"""Analytical checks for known-subset metrics and paired session intervals."""

# 装配 SimpleNamespace 依赖，使 test_cache_ab_metrics 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_cache_ab_metrics 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_cache_ab_metrics 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import UpstreamDispatchError

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import account_health

# 复用真实实现 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import initial_settings

# 复用真实实现 tools.cache_ab_probe，避免在本模块复制其规则
from tools.cache_ab_probe import paired_cluster_interval, summarize


# 定义函数 row，接收 read, total
def row(read=None, total=None, **kwargs):
    # 将 read、total、kwargs 交还调用方，作为 row 的处理结果
    return {"status": "known" if read is not None else "unknown", "cache_read_tokens": read,
            "total_input_tokens": total, "latency_ms": 1, **kwargs}


# 验证 unknown_input_is_excluded_and_zero_is_known 场景，使用独立测试输入和断言
def test_unknown_input_is_excluded_and_zero_is_known():
    # 为 unknown_input_is_excluded_and_zero_is_known 准备 value 场景数据
    value = summarize([row(96, 128), row(0, 128), row()])
    # 核对 value 满足 unknown_input_is_excluded_and_zero_is_known 的预期契约
    assert value["coverage"] == 2 / 3
    # 核对 value 满足 unknown_input_is_excluded_and_zero_is_known 的预期契约
    assert value["token_hit"] == .375
    # 核对 value 满足 unknown_input_is_excluded_and_zero_is_known 的预期契约
    assert value["request_hit"] == .5
    # 核对 value 满足 unknown_input_is_excluded_and_zero_is_known 的预期契约
    assert value["input_tokens"] == 256
    # 核对 value 满足 unknown_input_is_excluded_and_zero_is_known 的预期契约
    assert value["synthetic_known_input_cost_usd"] == "0.0003392"
    # 核对 summarize、row 满足 unknown_input_is_excluded_and_zero_is_known 的预期契约
    assert summarize([row()])["token_hit"] is None
    # 核对 summarize、row 满足 unknown_input_is_excluded_and_zero_is_known 的预期契约
    assert summarize([row(0, 0)])["token_hit"] is None


# 验证 paired_session_bootstrap_is_seeded_and_requires_multiple_sessions 场景，使用独立测试输入和断言
def test_paired_session_bootstrap_is_seeded_and_requires_multiple_sessions():
    # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
    rows = [row(0, 100, session=session, arm="A") for session in range(3)]
    # 推进 rows 的累计状态，让后续判定包含本轮处理结果
    rows += [row(50, 100, session=session, arm="B") for session in range(3)]
    # 核对 paired_cluster_interval、rows 满足 paired_session_bootstrap_is_seeded_and_requires_multiple_sessions 的预期契约
    assert paired_cluster_interval(rows, seed=2)["token_delta_ci95"] == [.5, .5]
    # 核对 paired_cluster_interval、rows 满足 paired_session_bootstrap_is_seeded_and_requires_multiple_sessions 的预期契约
    assert paired_cluster_interval(rows, seed=2) == paired_cluster_interval(rows, seed=2)
    # 核对 paired_cluster_interval、rows 满足 paired_session_bootstrap_is_seeded_and_requires_multiple_sessions 的预期契约
    assert paired_cluster_interval(rows[:1])["reason"] == "insufficient_sessions"


# 验证 all_unknown_interval_is_unavailable 场景，使用独立测试输入和断言
def test_all_unknown_interval_is_unavailable():
    # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
    rows = [row(session=session, arm=arm) for session in range(3) for arm in ("A", "B")]
    # 核对 paired_cluster_interval、rows 满足 all_unknown_interval_is_unavailable 的预期契约
    assert paired_cluster_interval(rows)["token_delta_ci95"] is None


# 验证 simulator_ttl_and_model_domain_boundaries_are_explicit 场景，使用独立测试输入和断言
def test_simulator_ttl_and_model_domain_boundaries_are_explicit():

    # 装配 json 依赖，使 test_simulator_ttl_and_model_domain_boundaries_are_explicit 使用标准接口完成其职责
    import json

    # 复用真实实现 test.support.prompt_cache_upstream，避免在本模块复制其规则
    from test.support.prompt_cache_upstream import PromptCacheProvider

    # 复用真实实现 tools.cache_ab_probe，避免在本模块复制其规则
    from tools.cache_ab_probe import payload

    # 为 simulator_ttl_and_model_domain_boundaries_are_explicit 准备 upstream 场景数据
    upstream = PromptCacheProvider(ttl=2)
    # 为 simulator_ttl_and_model_domain_boundaries_are_explicit 准备 body 场景数据
    body = payload("openai_chat", "prefix")
    # 定义函数 read，接收 account, request
    def read(account="account-1", request=None):
        # 为 read 准备 (_, _, content) 场景数据
        _, _, content = upstream.respond("/v1/chat/completions", {"authorization": "Bearer " + account}, request or body)
        # 将 json.loads、content 交还调用方，作为 read 的处理结果
        return json.loads(content)["usage"]["prompt_tokens_details"]["cached_tokens"]
    # 核对 read 满足 simulator_ttl_and_model_domain_boundaries_are_explicit 的预期契约
    assert read() == 0
    # 核对 read 满足 simulator_ttl_and_model_domain_boundaries_are_explicit 的预期契约
    assert read() == 96
    # 核对 read 满足 simulator_ttl_and_model_domain_boundaries_are_explicit 的预期契约
    assert read("account-2") == 0
    # 核对 read、body 满足 simulator_ttl_and_model_domain_boundaries_are_explicit 的预期契约
    assert read(request={**body, "model": "another-model"}) == 0
    # 核对 read 满足 simulator_ttl_and_model_domain_boundaries_are_explicit 的预期契约
    assert read() == 0


@pytest.mark.parametrize("stream", [False, True])
async def test_probe_honors_configured_account_health_before_http(monkeypatch, stream):
    """Synthetic bindings retain the real policy parser and cooldown gate."""

    # 复用真实实现 tools.cache_ab_probe，避免在本模块复制其规则
    from tools.cache_ab_probe import ProbeAdapter, command, payload

    # 为 probe_honors_configured_account_health_before_http 准备 config 场景数据
    config = {"account_health": {"version": 19, **initial_settings().model_dump()}}
    # 为 probe_honors_configured_account_health_before_http 准备 redis 场景数据
    redis = SimpleNamespace(eval=AsyncMock(return_value=["blocked", "0"]))
    # 为 probe_honors_configured_account_health_before_http 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(account_health, "get_redis", AsyncMock(return_value=redis))

    # 定义函数 unexpected_http，接收 request
    def unexpected_http(request):
        # 核对 unexpected_http 的调用或失败契约，防止仅返回成功而漏验副作用
        pytest.fail("configured cooldown must prevent provider HTTP")

    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.MockTransport(u… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.MockTransport(unexpected_http)) as client:
        # 为 probe_honors_configured_account_health_before_http 准备 adapter 场景数据
        adapter = ProbeAdapter("http://127.0.0.1:12345", client, enterprise_config=config)
        # 为 probe_honors_configured_account_health_before_http 准备 dispatch 场景数据
        dispatch = command("openai_chat", payload("openai_chat", "prefix", stream=stream))
        # 为 probe_honors_configured_account_health_before_http 准备 (provider, account, _, _, policy) 场景数据
        provider, account, _, _, policy = await adapter._load_binding(dispatch)
        # 核对 policy.model_dump、config 满足 probe_honors_configured_account_health_before_http 的预期契约
        assert policy.model_dump() == config["account_health"]
        # 核对 account.enterprise_id、dispatch.enterprise_id 满足 probe_honors_configured_account_health_before_http 的预期契约
        assert account.enterprise_id == dispatch.enterprise_id
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 probe_honors_configured_account_health_before_http 通过
        with pytest.raises(UpstreamDispatchError, match="account_cooling_down"):
            # 依据 stream 区分处理路径，保证 test_probe_honors_configured_account_health_before_http 只执行适用分支
            if stream:
                # 等待 adapter.open_stream 完成 test_probe_honors_configured_account_health_before_http 此阶段的边界操作
                await adapter.open_stream(dispatch)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待 adapter.dispatch 完成 test_probe_honors_configured_account_health_before_http 此阶段的边界操作
                await adapter.dispatch(dispatch)
        # 核对 redis.eval.await_args.args、account_health.health_key、account、pro… 满足 probe_honors_configured_account_healt…
        assert redis.eval.await_args.args[2] == account_health.health_key(account, provider, policy)

        # Resolve each supplied enterprise snapshot again, just like the real
        # adapter; no stale enabled/default policy is retained across bindings.
        config["account_health"]["enabled"] = False
        # 核对 Await[索引].enabled、adapter._load_binding、dispatch 满足 probe_honors_configured_account_health_before_http 的预期…
        assert (await adapter._load_binding(dispatch))[-1].enabled is False
