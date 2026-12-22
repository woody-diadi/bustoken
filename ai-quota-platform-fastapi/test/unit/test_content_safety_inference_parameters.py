"""BUG-26：参数真正进入四种协议，预览、持久用量及网络总超时保持一致。"""

# 模块说明：实现 test_content_safety_inference_parameters 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
import asyncio

# 装配 suppress 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
from contextlib import suppress

# 装配 json 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
import json

# 装配 monotonic 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
from time import monotonic

# 装配 SimpleNamespace 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_inference_parameters 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import review_usage

# 复用真实实现 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import (
    LOCAL_PROVIDER_TYPES,
    ControlledHttpClient,
    LocalInferenceAdapter,
    LocalInferenceError,
)

# 复用真实实现 app.utils.inference_parameters，避免在本模块复制其规则
from app.utils.inference_parameters import validate_inference_parameters

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session

# 复用真实实现 test.unit.test_content_review_usage，避免在本模块复制其规则
from test.unit.test_content_review_usage import calls

# 复用真实实现 test.unit.test_content_review_usage，避免在本模块复制其规则
from test.unit.test_content_review_usage import meter as meter

# 复用真实实现 test.unit.test_content_safety_local_preview，避免在本模块复制其规则
from test.unit.test_content_safety_local_preview import preview, snapshot

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import local_adapter

# 复用真实实现 test.unit.test_local_inference_behavior，避免在本模块复制其规则
from test.unit.test_local_inference_behavior import FakeWriter


# 业务意图：替换账户/传输边界，保留实际审核和协议适配；供应商默认刻意与策略不同。
def adapter_for_test(
    monkeypatch: pytest.MonkeyPatch, provider_type: str, *, output: str = '{"decision":"allow"}', metering: bool = False
) -> LocalInferenceAdapter:
    """替换账户/传输边界，保留实际审核和协议适配；供应商默认刻意与策略不同。"""
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = (
        {"response": output, "prompt_eval_count": 17, "eval_count": 9}
        if provider_type == "ollama"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else {"choices": [{"message": {"content": output}}], "usage": {"prompt_tokens": 17, "completion_tokens": 9}}
    )
    # 调用 local_adapter 获取 adapter，供后续业务分支继续处理。
    adapter = local_adapter(monkeypatch, body, metering=metering)
    # 准备 adapter.provider_type，作为当前流程的中间状态或输出数据。
    adapter.provider_type = provider_type
    # 准备 adapter.timeout_ms，作为当前流程的中间状态或输出数据。
    adapter.timeout_ms = 5000
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return adapter


# 业务意图：正式审核入口使用选定快照，避免连接业务库。
async def evaluate(workspace: dict[str, Any]) -> Any:
    """正式审核入口使用选定快照，避免连接业务库。"""
    # 调用 _preview_objects 获取 (policy, detection, masking, cel, providers)，供后续业务分支继续处理。
    policy, detection, masking, cel, providers = api._preview_objects(workspace)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await safety.evaluate_content(
        Session(),
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic",
        stage="input",
        value="synthetic input",
        policy=policy,
        detection_rules=detection,
        masking_rules=masking,
        cel_rules=cel,
        provider_configs=providers,
    )


# 业务意图：检查真正传给网络客户端的参数，而非仅检查高层方法调用。
def assert_parameters(adapter: LocalInferenceAdapter, timeout: int, temperature: float, tokens: int) -> None:
    """检查真正传给网络客户端的参数，而非仅检查高层方法调用。"""
    # 准备 sent，作为当前流程的中间状态或输出数据。
    sent = adapter.client.request.call_args.kwargs
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sent["timeout_ms"] == timeout
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sent["max_response_bytes"] == 256 * 1024
    # 准备 body，作为当前流程的中间状态或输出数据。
    body = sent["json_body"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["stream"] is False
    # 准备 parameters，作为当前流程的中间状态或输出数据。
    parameters = body["options"] if adapter.provider_type == "ollama" else body
    # 保证内部不变量成立，避免无效状态继续传播。
    assert parameters["temperature"] == temperature
    # 保证内部不变量成立，避免无效状态继续传播。
    assert parameters["num_predict" if adapter.provider_type == "ollama" else "max_tokens"] == tokens


# 业务意图：策略值覆盖供应商默认值，不再被测试推理的 15 秒、128 tokens 或固定温度覆盖。
@pytest.mark.parametrize("provider_type", sorted(LOCAL_PROVIDER_TYPES))
@pytest.mark.parametrize(
    "timeout,temperature,tokens", [(100, 0.0, 1), (100, 0.7, 512), (60000, 1.8, 8192), (120000, 2.0, 2**31 - 1)]
)
async def test_live_review_uses_policy_parameters(
    monkeypatch: pytest.MonkeyPatch, provider_type: str, timeout: int, temperature: float, tokens: int
) -> None:
    """策略值覆盖供应商默认值，不再被测试推理的 15 秒、128 tokens 或固定温度覆盖。"""
    # 调用 adapter_for_test 获取 adapter，供后续业务分支继续处理。
    adapter = adapter_for_test(monkeypatch, provider_type)
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        snapshot("active", llm_timeout_ms=timeout, llm_temperature=temperature, llm_max_tokens=tokens)
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "allow" and result.error_code is None
    # 调用 assert_parameters 完成当前阶段的外部交互或状态处理。
    assert_parameters(adapter, timeout, temperature, tokens)


# 业务意图：真实文本/文件路由分别取草稿和生效稿，并将不同参数传到底层。
@pytest.mark.parametrize("provider_type", sorted(LOCAL_PROVIDER_TYPES))
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["draft", "active"])
async def test_preview_uses_selected_snapshot_parameters(
    monkeypatch: pytest.MonkeyPatch, provider_type: str, endpoint: str, version: str
) -> None:
    """真实文本/文件路由分别取草稿和生效稿，并将不同参数传到底层。"""
    # 调用 adapter_for_test 获取 adapter，供后续业务分支继续处理。
    adapter = adapter_for_test(monkeypatch, provider_type)
    # 调用 snapshot 获取 active，供后续业务分支继续处理。
    active = snapshot("active", llm_timeout_ms=100, llm_temperature=0.7, llm_max_tokens=512)
    # 调用 snapshot 获取 draft，供后续业务分支继续处理。
    draft = snapshot("draft", llm_timeout_ms=60000, llm_temperature=1.2, llm_max_tokens=2048)
    # 调用 preview 获取 response，供后续业务分支继续处理。
    response = await preview(monkeypatch, endpoint, version, active, draft)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200 and response.json()["data"]["action"] == "allow"
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = (100, 0.7, 512) if version == "active" else (60000, 1.2, 2048)
    # 调用 assert_parameters 完成当前阶段的外部交互或状态处理。
    assert_parameters(adapter, *selected)


# 业务意图：完整解析超过 2000 字符的 JSON 并持久化成功用量，测试接口仍仅展示摘要。
@pytest.mark.parametrize("provider_type", sorted(LOCAL_PROVIDER_TYPES))
async def test_long_review_output_remains_complete_while_diagnostics_are_bounded(
    monkeypatch: pytest.MonkeyPatch, meter: Any, provider_type: str
) -> None:
    """完整解析超过 2000 字符的 JSON 并持久化成功用量，测试接口仍仅展示摘要。"""
    # 调用 dumps 获取 output，供后续业务分支继续处理。
    output = json.dumps({"decision": "allow", "reason": "x" * 2500})
    # 调用 adapter_for_test 获取 adapter，供后续业务分支继续处理。
    adapter = adapter_for_test(monkeypatch, provider_type, output=output, metering=True)
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(snapshot("active", llm_temperature=0.7, llm_max_tokens=2048))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "allow" and result.error_code is None
    # 调用 calls 获取 (row,)，供后续业务分支继续处理。
    (row,) = await calls(meter)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.status, row.decision, row.input_tokens, row.output_tokens) == ("success", "allow", 17, 9)
    # 调用 test_inference 获取 diagnostic，供后续业务分支继续处理。
    diagnostic = await adapter.test_inference(model="synthetic", prompt="reply OK", max_output_tokens=8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert diagnostic["output"] == output[:2000] and diagnostic["truncated"] is True
    # 调用 assert_parameters 完成当前阶段的外部交互或状态处理。
    assert_parameters(adapter, 5000, 0, 8)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(await calls(meter)) == 1


# 准备 INVALID_PARAMETERS，作为当前流程的中间状态或输出数据。
INVALID_PARAMETERS = (
    [("llm_timeout_ms", value, "LOCAL_INFERENCE_TIMEOUT_INVALID") for value in (None, True, 99, 120001, "100", 100.5)]
    + [("llm_temperature", value, "LOCAL_INFERENCE_TEMPERATURE_INVALID") for value in (None, True, -0.1, 2.1, "0.7")]
    + [
        ("llm_max_tokens", value, "LOCAL_INFERENCE_MAX_TOKENS_INVALID")
        for value in (None, True, 0, -1, 2**31, "512", 1.5)
    ]
)


# 业务意图：拒绝布尔、隐式类型转换、越界和空值，不能让数据库或适配器静默修正。
@pytest.mark.parametrize("field,value,code", INVALID_PARAMETERS)
def test_workspace_and_inference_share_strict_parameter_validation(field: str, value: Any, code: str) -> None:
    """拒绝布尔、隐式类型转换、越界和空值，不能让数据库或适配器静默修正。"""
    # 准备 policy，作为当前流程的中间状态或输出数据。
    policy = {**api._default_policy(), field: value}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match=code):
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        api._clean_workspace({"policy": policy})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match=code):
        # 调用 validate_inference_parameters 完成当前阶段的外部交互或状态处理。
        validate_inference_parameters(
            timeout_ms=policy["llm_timeout_ms"],
            temperature=policy["llm_temperature"],
            max_output_tokens=policy["llm_max_tokens"],
        )


# 业务意图：非有限浮点值不能进入 JSON 请求或持久化策略。
@pytest.mark.parametrize("temperature", [float("nan"), float("inf"), float("-inf")])
def test_temperature_must_be_finite(temperature: float) -> None:
    """非有限浮点值不能进入 JSON 请求或持久化策略。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="LOCAL_INFERENCE_TEMPERATURE_INVALID"):
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        api._clean_workspace({"policy": {"llm_temperature": temperature}})


# 业务意图：ASGI 保存路由实际翻译三类参数错误，校验失败不创建草稿或访问模型。
@pytest.mark.parametrize("language", ["zh-CN", "en"])
@pytest.mark.parametrize("field,value,code", [INVALID_PARAMETERS[2], INVALID_PARAMETERS[8], INVALID_PARAMETERS[-3]])
async def test_invalid_workspace_returns_translated_error_without_writes(
    monkeypatch: pytest.MonkeyPatch, language: str, field: str, value: Any, code: str
) -> None:
    """ASGI 保存路由实际翻译三类参数错误，校验失败不创建草稿或访问模型。"""

    # 复用真实实现 app.core.middleware，避免在本模块复制其规则
    from app.core.middleware import LanguageMiddleware

    # 复用真实实现 app.i18n，避免在本模块复制其规则
    from app.i18n import get_message

    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    app.include_router(api.router)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(LanguageMiddleware)
    # 调用 Session 获取 db，供后续业务分支继续处理。
    db = Session()
    # 准备 app.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[api.get_db] = lambda: db
    # 准备 app.dependency_overrides[api.require_admin_or_enterprise_ow…，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[api.require_admin_or_enterprise_owner] = lambda: SimpleNamespace(
        id=9, enterprise_id=7, is_admin=lambda: False
    )
    # 调用 AsyncMock 获取 ensure_policy，供后续业务分支继续处理。
    ensure_policy = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_ensure_policy", ensure_policy)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 调用 put 获取 response，供后续业务分支继续处理。
        response = await client.put(
            "/api/v1/content-safety/workspace",
            headers={"Accept-Language": language},
            json={
                "expected_draft_revision": 0,
                "workspace": {"policy": {field: value}},
                "comment": "synthetic validation",
            },
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["message"] == get_message(code, lang=language)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == code
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    ensure_policy.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not db.added and db.commits == 0


# 业务意图：温度与超时、token 上限一起绑定到审核调用的策略指纹。
def test_review_parameter_fingerprint_changes_with_temperature() -> None:
    """温度与超时、token 上限一起绑定到审核调用的策略指纹。"""
    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity = {"provider_model_id": 4, "provider_id": 6, "collection_id": 4, "endpoint_identity": "a" * 64, "provider_account_id": 5, "binding_id": 19, "model": "synthetic"}
    # 准备 policies，作为当前流程的中间状态或输出数据。
    policies = [api._preview_objects(snapshot("active", llm_temperature=value))[0] for value in (0.0, 0.7)]
    # 准备 hashes，作为当前流程的中间状态或输出数据。
    hashes = [
        review_usage.new_call(policy=policy, enterprise_id=7, stage="input", identity=identity, context=None)[
            "policy_hash"
        ]
        for policy in policies
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert hashes[0] != hashes[1]


# 业务意图：合成 DNS 阻塞，用真实计时证明总超时包含解析阶段。
async def slow_resolver(_hostname: str, _port: int) -> tuple[str, ...]:
    """合成 DNS 阻塞，用真实计时证明总超时包含解析阶段。"""
    # 调用 sleep 完成当前阶段的外部交互或状态处理。
    await asyncio.sleep(10)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ("10.0.0.2",)


# 业务意图：真实客户端在 DNS 阶段超时，记账完成且失败策略正确，不触达网络连接。
@pytest.mark.parametrize("mode,action", [("block", "block"), ("continue", "log")])
async def test_real_timeout_preserves_failure_mode_and_durable_usage(
    monkeypatch: pytest.MonkeyPatch, meter: Any, mode: str, action: str
) -> None:
    """真实客户端在 DNS 阶段超时，记账完成且失败策略正确，不触达网络连接。"""
    # 调用 adapter_for_test 获取 adapter，供后续业务分支继续处理。
    adapter = adapter_for_test(monkeypatch, "ollama", metering=True)
    # 调用 ControlledHttpClient 获取 adapter.client，供后续业务分支继续处理。
    adapter.client = ControlledHttpClient(slow_resolver)
    # 调用 AsyncMock 获取 connection，供后续业务分支继续处理。
    connection = AsyncMock(side_effect=AssertionError("unexpected network access"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "open_connection", connection)
    # 调用 monotonic 获取 started，供后续业务分支继续处理。
    started = monotonic()
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(snapshot("active", llm_timeout_ms=100, llm_failure_mode=mode))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert monotonic() - started < 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == action and result.error_code == "content_provider_unavailable"
    # 调用 calls 获取 (row,)，供后续业务分支继续处理。
    (row,) = await calls(meter)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.status == "error" and row.usage_quality == "unknown" and row.finished_at is not None
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    connection.assert_not_awaited()


# 业务意图：单次读取都未超时但累计超时时必须停止，不能每读一行重新获得完整预算。
async def test_network_timeout_covers_combined_reads_and_closes_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    """单次读取都未超时但累计超时时必须停止，不能每读一行重新获得完整预算。"""

    # 复用真实实现 test.unit.test_local_inference_behavior，避免在本模块复制其规则
    from test.unit.test_local_inference_behavior import POLICY

    # 调用 StreamReader 获取 reader，供后续业务分支继续处理。
    reader = asyncio.StreamReader()
    # 调用 FakeWriter 获取 writer，供后续业务分支继续处理。
    writer = FakeWriter()
    # 调用 iter 获取 lines，供后续业务分支继续处理。
    lines = iter([b"HTTP/1.1 200 OK\r\n", b"Content-Length: 2\r\n", b"\r\n"])

    # 业务意图：每段延迟小于单步超时，全部段落之和超过调用预算。
    async def delayed_line() -> bytes:
        """每段延迟小于单步超时，全部段落之和超过调用预算。"""
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(0.045)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return next(lines)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reader, "readline", delayed_line)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reader, "readexactly", AsyncMock(return_value=b"{}"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "open_connection", AsyncMock(return_value=(reader, writer)))
    # 调用 ControlledHttpClient 获取 client，供后续业务分支继续处理。
    client = ControlledHttpClient(AsyncMock(return_value=("10.0.0.2",)))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LocalInferenceError) as exc:
        # 调用 request 完成当前阶段的外部交互或状态处理。
        await client.request(
            method="GET", url="http://node.internal.example:8000/v1/models", policy=POLICY, timeout_ms=100
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exc.value.code == "LOCAL_ENDPOINT_TIMEOUT" and writer.closed


# 业务意图：用即时合成响应记录真正的等待预算，验证底层不再把大于 30 秒的值截短。
@pytest.mark.parametrize("timeout", [60000, 120000])
async def test_transport_does_not_silently_cap_long_timeouts(monkeypatch: pytest.MonkeyPatch, timeout: int) -> None:
    """用即时合成响应记录真正的等待预算，验证底层不再把大于 30 秒的值截短。"""

    # 复用真实实现 test.unit.test_local_inference_behavior，避免在本模块复制其规则
    from test.unit.test_local_inference_behavior import POLICY

    # 调用 StreamReader 获取 reader，供后续业务分支继续处理。
    reader = asyncio.StreamReader()
    # 调用 feed_data 完成当前阶段的外部交互或状态处理。
    reader.feed_data(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
    # 调用 feed_eof 完成当前阶段的外部交互或状态处理。
    reader.feed_eof()
    # 调用 FakeWriter 获取 writer，供后续业务分支继续处理。
    writer = FakeWriter()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "open_connection", AsyncMock(return_value=(reader, writer)))
    # 准备 wait，作为当前流程的中间状态或输出数据。
    wait = asyncio.wait_for
    # 调用 AsyncMock 获取 spy，供后续业务分支继续处理。
    spy = AsyncMock(wraps=wait)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "wait_for", spy)
    # 调用 ControlledHttpClient 获取 client，供后续业务分支继续处理。
    client = ControlledHttpClient(AsyncMock(return_value=("10.0.0.2",)))
    # 调用 request 获取 result，供后续业务分支继续处理。
    result = await client.request(
        method="GET", url="http://node.internal.example:8000/v1/models", policy=POLICY, timeout_ms=timeout
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.json() == {} and writer.closed
    # 准备 budgets，作为当前流程的中间状态或输出数据。
    budgets = [call.kwargs["timeout"] for call in spy.call_args_list]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert budgets[0] == timeout / 1000 and all(value > 30 for value in budgets)


# 业务意图：取消应立即传播并关闭连接，不能被挂起的 wait_closed 拖到长超时结束。
async def test_cancellation_closes_socket_without_waiting_for_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    """取消应立即传播并关闭连接，不能被挂起的 wait_closed 拖到长超时结束。"""

    # 复用真实实现 test.unit.test_local_inference_behavior，避免在本模块复制其规则
    from test.unit.test_local_inference_behavior import POLICY

    # 调用 StreamReader 获取 reader，供后续业务分支继续处理。
    reader = asyncio.StreamReader()
    # 调用 FakeWriter 获取 writer，供后续业务分支继续处理。
    writer = FakeWriter()
    # 调用 Event 获取 entered，供后续业务分支继续处理。
    entered = asyncio.Event()

    # 业务意图：阻塞读取，直到外层任务主动取消。
    async def wait_line() -> bytes:
        """阻塞读取，直到外层任务主动取消。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 Future 完成当前阶段的外部交互或状态处理。
        await asyncio.Future()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return b""

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(reader, "readline", wait_line)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(writer, "wait_closed", AsyncMock(side_effect=lambda: asyncio.sleep(10)))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(asyncio, "open_connection", AsyncMock(return_value=(reader, writer)))
    # 调用 ControlledHttpClient 获取 client，供后续业务分支继续处理。
    client = ControlledHttpClient(AsyncMock(return_value=("10.0.0.2",)))
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(
        client.request(
            method="GET", url="http://node.internal.example:8000/v1/models", policy=POLICY, timeout_ms=120000
        )
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(entered.wait(), timeout=1)
        # 调用 cancel 完成当前阶段的外部交互或状态处理。
        task.cancel()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(asyncio.CancelledError):
            # 调用 wait_for 完成当前阶段的外部交互或状态处理。
            await asyncio.wait_for(task, timeout=1)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert writer.closed
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        writer.wait_closed.assert_not_awaited()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 cancel 完成当前阶段的外部交互或状态处理。
        task.cancel()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with suppress(asyncio.CancelledError):
            # 调用 task 完成当前阶段的外部交互或状态处理。
            await task
