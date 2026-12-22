"""Contract tests for the unified local-inference supply capability."""

# 模块说明：实现 test_local_inference_supply 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_local_inference_supply 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_local_inference_supply 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import (
    LOCAL_PROVIDER_TYPES,
    ControlledHttpClient,
    ControlledHttpResponse,
    LocalInferenceAdapter,
    LocalInferenceError,
    NetworkPolicySnapshot,
    normalize_endpoint,
    validate_adapter_config,
)

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    LocalInferenceModelSync,
    LocalInferenceNetworkPolicy,
    ProviderAccount,
)

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 app.main，避免在本模块复制其规则
from app.main import app


# 调用 NetworkPolicySnapshot 获取 POLICY，供后续业务分支继续处理。
POLICY = NetworkPolicySnapshot(
    allowed_cidrs=("10.0.0.0/8",),
    allowed_host_patterns=("*.internal.example",),
    allowed_dns_suffixes=("internal.example",),
    allowed_ports=(8000, 11434),
    allowed_schemes=("http", "https"),
)


# 业务意图：封装测试场景使用的类型 FakeClient 状态、数据或协议替身。
class FakeClient:
    """封装测试场景使用的类型 FakeClient 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, provider_type: str) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.provider_type，作为当前流程的中间状态或输出数据。
        self.provider_type = provider_type
        # 准备 self.models_requests，作为当前流程的中间状态或输出数据。
        self.models_requests = 0

    # 业务意图：为测试场景构造 方法 request 所需的输入、状态或替身。
    async def request(self, **kwargs):
        """为测试场景构造 方法 request 所需的输入、状态或替身。"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = kwargs["url"]
        # 根据 url.endswith('/api/version') and kwargs['method'] == 'GET' 选择对应业务分支。
        if url.endswith("/api/version") and kwargs["method"] == "GET":
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {"version": "0.4"}
        # 根据 url.endswith('/models') and kwargs['method'] == 'GET' 选择对应业务分支。
        elif url.endswith("/models") and kwargs["method"] == "GET":
            # 准备 self.models_requests，作为当前流程的中间状态或输出数据。
            self.models_requests += 1
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = (
                {"data": []} if self.models_requests == 1 else {"data": [{"id": "local-chat", "owned_by": "local"}]}
            )
        # 根据 url.endswith('/api/tags') 选择对应业务分支。
        elif url.endswith("/api/tags"):
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {"models": [{"name": "llama3.2:3b", "size": 12}]}
        # 根据 kwargs['method'] == 'GET' 选择对应业务分支。
        elif kwargs["method"] == "GET":
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {"data": [{"id": "local-chat", "owned_by": "local"}]}
        # 根据 self.provider_type == 'ollama' 选择对应业务分支。
        elif self.provider_type == "ollama":
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {"response": "OK", "prompt_eval_count": 2, "eval_count": 1}
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = {
                "choices": [{"message": {"content": "OK"}}],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1},
            }
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ControlledHttpResponse(
            status_code=200,
            headers={"content-type": "application/json"},
            body=json.dumps(payload).encode(),
            latency_ms=12,
            remote_ip="10.0.0.2",
        )


# 业务意图：验证 方法 test_endpoint_normalization 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    ("provider_type", "endpoint", "expected"),
    [
        ("ollama", "http://ollama.internal.example:11434/v1/", "http://ollama.internal.example:11434"),
        ("vllm_openai", "http://vllm.internal.example:8000", "http://vllm.internal.example:8000/v1"),
        ("localai_openai", "http://localai.internal.example:8000/v1/", "http://localai.internal.example:8000/v1"),
        (
            "openai_compatible_local",
            "https://gateway.internal.example:8000",
            "https://gateway.internal.example:8000/v1",
        ),
    ],
)
def test_endpoint_normalization(provider_type, endpoint, expected):
    """验证 方法 test_endpoint_normalization 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert normalize_endpoint(provider_type, endpoint) == expected


# 业务意图：验证 方法 test_four_adapters_share_probe_discovery_and_test_contract 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("provider_type", sorted(LOCAL_PROVIDER_TYPES))
async def test_four_adapters_share_probe_discovery_and_test_contract(provider_type):
    """验证 方法 test_four_adapters_share_probe_discovery_and_test_contract 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 FakeClient 获取 client，供后续业务分支继续处理。
    client = FakeClient(provider_type)
    # 准备 endpoint，作为当前流程的中间状态或输出数据。
    endpoint = (
        "http://ollama.internal.example:11434" if provider_type == "ollama" else "http://model.internal.example:8000"
    )
    # 调用 LocalInferenceAdapter 获取 adapter，供后续业务分支继续处理。
    adapter = LocalInferenceAdapter(provider_type, endpoint, POLICY, client=client)

    # 调用 probe 获取 probe，供后续业务分支继续处理。
    probe = await adapter.probe()
    # 调用 discover_models 获取 models，供后续业务分支继续处理。
    models = await adapter.discover_models()
    # 调用 test_inference 获取 result，供后续业务分支继续处理。
    result = await adapter.test_inference(
        model=models[0]["remote_model_id"],
        prompt="reply OK",
        max_output_tokens=8,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert probe["status"] == "healthy"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert models[0]["capabilities"]["chat"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {
        "output": "OK",
        "truncated": False,
        "latency_ms": 12,
        "prompt_tokens": 2,
        "completion_tokens": 1,
    }


# 业务意图：验证 方法 test_adapter_config_rejects_secrets_and_arbitrary_fields 覆盖的业务场景、约束条件和异常边界。
def test_adapter_config_rejects_secrets_and_arbitrary_fields():
    """验证 方法 test_adapter_config_rejects_secrets_and_arbitrary_fields 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError, match="凭据服务"):
        # 调用 validate_adapter_config 完成当前阶段的外部交互或状态处理。
        validate_adapter_config({"api_key": "secret"})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError, match="未授权字段"):
        # 调用 validate_adapter_config 完成当前阶段的外部交互或状态处理。
        validate_adapter_config({"adapter_class": "package.DynamicAdapter"})


# 业务意图：验证 方法 test_controlled_client_rejects_dns_rebinding_before_connect 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_controlled_client_rejects_dns_rebinding_before_connect():
    """验证 方法 test_controlled_client_rejects_dns_rebinding_before_connect 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = 0

    # 业务意图：为测试场景构造 方法 resolver 所需的输入、状态或替身。
    async def resolver(_hostname, _port):
        """为测试场景构造 方法 resolver 所需的输入、状态或替身。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal calls
        # 准备 calls，作为当前流程的中间状态或输出数据。
        calls += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ("10.0.0.2",) if calls == 1 else ("10.0.0.3",)

    # 调用 ControlledHttpClient 获取 client，供后续业务分支继续处理。
    client = ControlledHttpClient(resolver)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 request 完成当前阶段的外部交互或状态处理。
        await client.request(
            method="GET",
            url="http://node.internal.example:8000/v1/models",
            policy=POLICY,
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_ENDPOINT_DNS_CHANGED"


# 业务意图：验证 方法 test_controlled_client_always_blocks_metadata_addresses 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_controlled_client_always_blocks_metadata_addresses():
    """验证 方法 test_controlled_client_always_blocks_metadata_addresses 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：为测试场景构造 方法 resolver 所需的输入、状态或替身。
    async def resolver(_hostname, _port):
        """为测试场景构造 方法 resolver 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ("169.254.169.254",)

    # 调用 ControlledHttpClient 获取 client，供后续业务分支继续处理。
    client = ControlledHttpClient(resolver)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as captured:
        # 调用 request 完成当前阶段的外部交互或状态处理。
        await client.request(
            method="GET",
            url="http://node.internal.example:8000/v1/models",
            policy=NetworkPolicySnapshot(
                allowed_cidrs=("0.0.0.0/0",),
                allowed_host_patterns=("*.internal.example",),
                allowed_dns_suffixes=(),
                allowed_ports=(8000,),
                allowed_schemes=("http",),
            ),
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured.value.code == "LOCAL_ENDPOINT_METADATA_BLOCKED"


# 业务意图：验证 方法 test_models_express_network_probe_sync_and_discovery_state 覆盖的业务场景、约束条件和异常边界。
def test_models_express_network_probe_sync_and_discovery_state():
    """验证 方法 test_models_express_network_probe_sync_and_discovery_state 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 account_columns，作为当前流程的中间状态或输出数据。
    account_columns = ProviderAccount.__table__.columns
    # 准备 binding_columns，作为当前流程的中间状态或输出数据。
    binding_columns = ProviderAccountModel.__table__.columns
    # 准备 policy_columns，作为当前流程的中间状态或输出数据。
    policy_columns = LocalInferenceNetworkPolicy.__table__.columns
    # 准备 sync_columns，作为当前流程的中间状态或输出数据。
    sync_columns = LocalInferenceModelSync.__table__.columns
    # 准备 content_columns，作为当前流程的中间状态或输出数据。
    content_columns = ContentSafetyPolicy.__table__.columns

    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"network_policy_id", "last_probe_status", "last_probe_code"} <= set(account_columns.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {
        "remote_model_id",
        "discovery_status",
        "is_manually_disabled",
        "missing_since",
        "consecutive_missing",
    } <= set(binding_columns.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    # 聚合目录不定义企业集合归组，资格由企业账号绑定与显式来源共同决定。
    assert "collection_id" not in ProviderModel.__table__.columns
    # 核对 ProviderAccountModel.__table__.columns.enterprise… 满足 models_express_network_probe_sync_and_discovery_state 的预…
    assert not ProviderAccountModel.__table__.columns.enterprise_id.nullable
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"allowed_cidrs", "allowed_ports", "allow_loopback"} <= set(policy_columns.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"target_type", "status", "discovered_count", "missing_count"} <= set(sync_columns.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {"local_account_pool_id", "local_collection_id"} <= set(content_columns.keys())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "local_provider_id" not in content_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "local_model_name" not in content_columns


# 业务意图：验证 方法 test_openapi_exposes_new_management_contract_without_old_route 覆盖的业务场景、约束条件和异常边界。
def test_openapi_exposes_new_management_contract_without_old_route():
    """验证 方法 test_openapi_exposes_new_management_contract_without_old_route 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 set 获取 paths，供后续业务分支继续处理。
    paths = set(app.openapi()["paths"])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/management/local-inference/providers" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/management/local-inference/inference-tests" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "/api/v1/management/local-inference/providers/{provider_id}/model-matrix" in paths
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(path.startswith("/api/v1/enterprise/local-llm/instances") for path in paths)
