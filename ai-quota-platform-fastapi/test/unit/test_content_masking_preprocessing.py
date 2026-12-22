"""BUG-18：前置脱敏独立执行，检测只读，失败不允许原文到达后续服务。"""

# 模块说明：实现 test_content_masking_preprocessing 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 deepcopy 依赖，使 test_content_masking_preprocessing 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_content_masking_preprocessing 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_masking_preprocessing 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_masking_preprocessing 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_masking_preprocessing 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_masking_preprocessing 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_admission as admission

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations.content_masking，避免在本模块复制其规则
from app.domains.integrations.content_masking import compile_masking_rule, mask_input
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import evaluate, policy, rule, validate

# 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
from test.unit.test_be08_gateway_admission_acceptance import Factory, common

# 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
from test.unit.test_be08_gateway_admission_acceptance import Result as AdmissionResult

# 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
from test.unit.test_be08_gateway_admission_acceptance import Session as AdmissionSession

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session

# 复用真实实现 test.unit.test_content_safety_coverage，避免在本模块复制其规则
from test.unit.test_content_safety_coverage import query_statistics

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import cloud_transport, local_adapter, writer


# 准备 PAYLOADS，作为当前流程的中间状态或输出数据。
PAYLOADS = [
    (
        "openai_chat",
        {
            "model": "secret",
            "metadata": {"secret": "secret"},
            "messages": [
                {
                    "role": "secret",
                    "content": [{"type": "text", "text": "secret\nsecret"}],
                    "tool_calls": [
                        {
                            "id": "secret",
                            "type": "function",
                            "function": {
                                "name": "secret",
                                "arguments": '{"secret":"secret","number":12}',
                            },
                        }
                    ],
                }
            ],
        },
        3,
    ),
    (
        "openai_responses",
        {
            "model": "secret",
            "instructions": "secret",
            "previous_response_id": "secret",
            "input": [
                {"role": "secret", "content": [{"type": "input_text", "text": "secret"}]},
                {"type": "function_call", "call_id": "secret", "name": "secret", "arguments": '{"key":"secret"}'},
                {"type": "function_call_output", "call_id": "secret", "output": "secret"},
            ],
        },
        4,
    ),
    (
        "anthropic_messages",
        {
            "model": "secret",
            "system": [{"type": "text", "text": "secret"}],
            "messages": [
                {
                    "role": "secret",
                    "content": [
                        {"type": "text", "text": "secret"},
                        {"type": "tool_use", "id": "secret", "name": "secret", "input": {"secret": ["secret", 12]}},
                        {
                            "type": "tool_result",
                            "tool_use_id": "secret",
                            "content": [{"type": "text", "text": "secret"}],
                        },
                    ],
                }
            ],
        },
        4,
    ),
]


# 业务意图：三协议全部正文匹配被替换，工具参数保持合法 JSON，模型和角色不被误改。
@pytest.mark.parametrize("protocol,payload,expected_count", PAYLOADS)
def test_protocol_text_and_tool_data_preserve_structure(protocol: str, payload: Any, expected_count: int) -> None:
    """三协议全部正文匹配被替换，工具参数保持合法 JSON，模型和角色不被误改。"""
    # 调用 deepcopy 获取 original，供后续业务分支继续处理。
    original = deepcopy(payload)
    # 调用 compile_masking_rule 获取 (compiled, replacement)，供后续业务分支继续处理。
    compiled, replacement = compile_masking_rule(rule(1, "secret", "mask", replacement='[安全"文本]'))
    # 调用 mask_input 获取 (output, count)，供后续业务分支继续处理。
    output, count = mask_input(payload, protocol, compiled, replacement)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert count == expected_count and payload == original
    # 保证内部不变量成立，避免无效状态继续传播。
    assert output["model"] == "secret"
    # 根据 protocol == 'openai_chat' 选择对应业务分支。
    if protocol == "openai_chat":
        # 准备 message，作为当前流程的中间状态或输出数据。
        message = output["messages"][0]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert message["role"] == "secret" and output["metadata"] == original["metadata"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert message["content"][0]["text"] == replacement + "\n" + replacement
        # 准备 call，作为当前流程的中间状态或输出数据。
        call = message["tool_calls"][0]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert call["id"] == call["function"]["name"] == "secret"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert json.loads(call["function"]["arguments"]) == {"secret": replacement, "number": 12}
    # 根据 protocol == 'openai_responses' 选择对应业务分支。
    elif protocol == "openai_responses":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert output["instructions"] == replacement and output["previous_response_id"] == "secret"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert output["input"][0]["content"][0]["text"] == replacement
        # 保证内部不变量成立，避免无效状态继续传播。
        assert json.loads(output["input"][1]["arguments"]) == {"key": replacement}
        # 保证内部不变量成立，避免无效状态继续传播。
        assert output["input"][2]["output"] == replacement and output["input"][2]["call_id"] == "secret"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert output["system"][0]["text"] == replacement
        # 准备 blocks，作为当前流程的中间状态或输出数据。
        blocks = output["messages"][0]["content"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert blocks[0]["text"] == blocks[2]["content"][0]["text"] == replacement
        # 保证内部不变量成立，避免无效状态继续传播。
        assert blocks[1]["input"] == {"secret": [replacement, 12]}
        # 保证内部不变量成立，避免无效状态继续传播。
        assert blocks[1]["id"] == blocks[1]["name"] == blocks[2]["tool_use_id"] == "secret"


# 业务意图：检测开关关闭时仍脱敏，未执行的检测不被标成通过。
@pytest.mark.parametrize("switch", ["enabled", "input_validation_enabled", "regex_enabled"])
async def test_masking_runs_independently_of_detection_switches(monkeypatch: pytest.MonkeyPatch, switch: str) -> None:
    """检测开关关闭时仍脱敏，未执行的检测不被标成通过。"""
    # 准备 (cloud, local)，作为当前流程的中间状态或输出数据。
    cloud, local = AsyncMock(), AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        {"messages": [{"content": "secret secret"}]},
        stage="input",
        active_policy=policy(**{switch: False}),
        masking=(rule(1, "secret", "mask"),),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.output["messages"][0]["content"] == "**** ****" and result.decision == "allowed"
    # 准备 mask，作为当前流程的中间状态或输出数据。
    mask = result.coverage["detectors"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert mask["status"] == "matched" and mask["replacements"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["status"] == "skipped" for item in result.coverage["detectors"][1:])
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cloud.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()


# 业务意图：只有已发布脱敏规则、没有检测策略时，仍不能发送原文。
async def test_masking_does_not_require_detection_policy() -> None:
    """只有已发布脱敏规则、没有检测策略时，仍不能发送原文。"""
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session([Result([rule(1, "secret", "mask")])], scalar=None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(session, "secret") == "****"
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "mask" and event.metadata_json["coverage"]["detectors"][1]["reason"] == "policy_missing"


# 业务意图：草稿拒绝坏配置；绕过配置入口时也阻断，返回结果不含原文或部分脱敏内容。
@pytest.mark.parametrize(
    "configuration",
    [
        {"pattern": "["},
        {"replacement": r"\g<missing>"},
        {"replacement": None},
        {"rule_type": "position"},
        {"mask_mode": "partial"},
        {"pattern": ""},
    ],
)
@pytest.mark.parametrize("enabled", [False, True])
async def test_invalid_masking_rejects_before_detectors(
    monkeypatch: pytest.MonkeyPatch,
    configuration: dict[str, Any],
    enabled: bool,
) -> None:
    """草稿拒绝坏配置；绕过配置入口时也阻断，返回结果不含原文或部分脱敏内容。"""
    # 准备 config，作为当前流程的中间状态或输出数据。
    config = {"name": "invalid", "rule_type": "regex", "pattern": "secret", "replacement": "****", **configuration}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="CONTENT_MASK_CONFIGURATION_INVALID"):
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        api._clean_workspace({"masking_rules": [config]})
    # 准备 (cloud, local)，作为当前流程的中间状态或输出数据。
    cloud, local = AsyncMock(), AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "secret",
        stage="input",
        active_policy=policy(enabled=enabled, cloud_enabled=True, local_llm_enabled=True),
        masking=(rule(1, "secret", "mask"), SimpleNamespace(id=2, **config)),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "block" and result.output is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.error_code == "CONTENT_MASK_CONFIGURATION_INVALID"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["detectors"][0]["status"] == "error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.primary_rule["rule_id"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        api._public_matched_rules(
            result.matched_paths,
            {
                "rule_snapshot_version": 1,
                "matched_rules": list(result.matched_rules),
            },
        )[-1]["outcome"]
        == "error"
    )
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cloud.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()


# 业务意图：不能安全处理的正文结构与工具参数不允许静默跳过。
@pytest.mark.parametrize(
    "payload",
    [
        {"messages": [{"content": [{"type": "unknown_text", "body": "secret"}]}]},
        {"messages": [{"tool_calls": [{"function": {"arguments": "invalid JSON secret"}}]}]},
        {"messages": [{"tool_calls": [{"type": "custom", "custom": {"input": "secret"}}]}]},
    ],
)
async def test_unsupported_content_rejects_without_returning_original(payload: Any) -> None:
    """不能安全处理的正文结构与工具参数不允许静默跳过。"""
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(payload, stage="input", active_policy=policy(), masking=(rule(1, "secret", "mask"),))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.error_code == "CONTENT_MASK_CONTENT_UNSUPPORTED" and result.output is None


# 业务意图：实际原文的换行、引号不受 JSON 转义影响，空替换可删除全部匹配内容。
@pytest.mark.parametrize(
    "value,pattern,replacement,expected",
    [
        ("line\nsecret", "line\nsecret", "safe", "safe"),
        ('quote"secret', 'quote"secret', "", ""),
        ("秘密" * 3, "秘密", "****", "****" * 3),
    ],
)
async def test_raw_text_matching_covers_escapes_and_all_occurrences(
    value: str,
    pattern: str,
    replacement: str,
    expected: str,
) -> None:
    """实际原文的换行、引号不受 JSON 转义影响，空替换可删除全部匹配内容。"""
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        value, stage="input", active_policy=policy(), masking=(rule(1, pattern, "mask", replacement=replacement),)
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.output == expected and result.action == "mask"


# 业务意图：真实 HTTP/本地适配器的 mask 响应不能改写正文，也不能按失败放行策略降级。
@pytest.mark.parametrize("source", ["cloud", "local"])
@pytest.mark.parametrize("failure_mode", ["allow", "continue", "block"])
@pytest.mark.parametrize("value", ["pin", {"messages": [{"content": "pin"}]}])
async def test_provider_mask_is_protocol_error_and_always_rejected(
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    failure_mode: str,
    value: Any,
) -> None:
    """真实 HTTP/本地适配器的 mask 响应不能改写正文，也不能按失败放行策略降级。"""
    # 准备 response，作为当前流程的中间状态或输出数据。
    response = {"decision": "mask", "masked_content": "UNTRUSTED_REWRITE"}
    # 根据 source == 'cloud' 选择对应业务分支。
    if source == "cloud":
        # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
        cloud_transport(monkeypatch, lambda request: httpx.Response(200, json=response))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
        local_adapter(monkeypatch, {"response": json.dumps(response)})
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=source == "cloud", local=source == "local", failure_mode=failure_mode, mask=True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError, match="CONTENT_PROVIDER_MASK_UNSUPPORTED"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, value)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "block" and "UNTRUSTED_REWRITE" not in event.masked_excerpt
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["detectors"][0]["status"] == "matched"
    # 准备 evidence，作为当前流程的中间状态或输出数据。
    evidence = event.provider_response_json if source == "cloud" else event.llm_response_json
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence["attempts"][0]["status"] == "error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert evidence["attempts"][0]["error"]["code"] == "CONTENT_PROVIDER_MASK_UNSUPPORTED"


# 业务意图：实际云检测收到的 JSON 正文就是 validate_content 返回给网关的对象。
@pytest.mark.parametrize("protocol,payload,_count", PAYLOADS)
async def test_detection_and_delivery_use_identical_masked_payload(
    monkeypatch: pytest.MonkeyPatch,
    protocol: str,
    payload: Any,
    _count: int,
) -> None:
    """实际云检测收到的 JSON 正文就是 validate_content 返回给网关的对象。"""
    # 准备 captured，作为当前流程的中间状态或输出数据。
    captured: list[Any] = []

    # 业务意图：记录实际网络请求，返回额外改写字段也不得影响转发内容。
    def detector(request: httpx.Request) -> httpx.Response:
        """记录实际网络请求，返回额外改写字段也不得影响转发内容。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        captured.append(json.loads(json.loads(request.content)["content"]))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "allow", "masked_content": "UNTRUSTED_REWRITE"})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, detector)
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer()
    # 调用 Result 获取 session.responses[0]，供后续业务分支继续处理。
    session.responses[0] = Result([rule(1, "secret", "mask")])
    # 调用 validate_content 获取 delivered，供后续业务分支继续处理。
    delivered = await collect_content_event(
        session, safety.validate_content, session,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="mask-equality",
        protocol=protocol,
        model="secret",
        stage="input",
        value=payload,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert captured == [delivered] and delivered != payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert delivered["model"] == "secret"


# 业务意图：生产准入在流式和非流式路径均传递脱敏正文，检测关闭不绕过脱敏。
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
async def test_production_admission_delivers_masked_body(
    monkeypatch: pytest.MonkeyPatch,
    stream: bool,
    protocol: str,
) -> None:
    """生产准入在流式和非流式路径均传递脱敏正文，检测关闭不绕过脱敏。"""
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "model": "secret",
        **(
            {"input": "secret"}
            if protocol == "openai_responses"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {"messages": [{"role": "user", "content": "secret"}]}
        ),
    }
    # 调用 common 获取 (_, _, _, services)，供后续业务分支继续处理。
    _, _, _, services = common()
    # 调用 AdmissionSession 获取 session，供后续业务分支继续处理。
    session = AdmissionSession(
        results=(
            AdmissionResult([rule(1, "secret", "mask")]),
            AdmissionResult(scalar=SimpleNamespace(id=4005)),
        )
    )
    # 准备 session.added，作为当前流程的中间状态或输出数据。
    session.added = []
    # 准备 session.add，作为当前流程的中间状态或输出数据。
    session.add = session.added.append
    # 调用 AsyncMock 获取 session.flush，供后续业务分支继续处理。
    session.flush = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_content_policy", AsyncMock(return_value=policy(enabled=False)))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 调用 SimpleNamespace 获取 alias，供后续业务分支继续处理。
    alias = SimpleNamespace(
        id=31,
        alias="secret",
        normalized_alias="secret",
        client_type=protocol,
        normalization_version="alias-v1",
        collection_id=30,
        collection_code="secret",
        model_family="synthetic",
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission,
        "SqlAlchemyRateCatalogSource",
        lambda *args: SimpleNamespace(find_aliases=AsyncMock(return_value=[alias])),
    )
    # 调用 SimpleNamespace 获取 routing，供后续业务分支继续处理。
    routing = SimpleNamespace(policy_id=1, policy_version=2, candidate_snapshot={"candidates": []})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission, "SqlAlchemyRoutingResolver", lambda _: SimpleNamespace(resolve=AsyncMock(return_value=routing))
    )
    # 遍历 ('AdmissionContext', 'RequestIdentity', 'AdmissionCommand')，逐项执行当前集合的处理逻辑。
    for name in ("AdmissionContext", "RequestIdentity", "AdmissionCommand"):
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(admission, name, lambda **values: SimpleNamespace(**values))
    # 调用 外部操作 获取 result，供后续业务分支继续处理。
    result = await collect_content_event(
        session, admission.ProductionGatewayAdmission(Factory(session), services),
        raw_key="synthetic",
        body=payload,
        protocol=protocol,
        idempotency_key=None,
        client_ip="203.0.113.1",
        stream=stream,
    )
    # 调用 mask_input 获取 (expected, _)，供后续业务分支继续处理。
    expected, _ = mask_input(payload, protocol, *compile_masking_rule(rule(1, "secret", "mask")))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.outbound_body == expected and result.outbound_body != payload
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1 and session.added[0].action == "mask"


# 业务意图：实际事件库的脱敏率按前置执行证据统计，后续阻断/记录不丢失脱敏事实。
@pytest.mark.parametrize("action", ["block", "log"])
async def test_masking_statistics_survive_later_detection_action(event_db: Any, action: str) -> None:
    """实际事件库的脱敏率按前置执行证据统计，后续阻断/记录不丢失脱敏事实。"""
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result([rule(1, "secret", "mask")]), Result([rule(2, "risk", action)])), scalar=policy())
    # 根据 action == 'block' 选择对应业务分支。
    if action == "block":
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(safety.ContentSafetyRejectedError):
            # 调用 validate 完成当前阶段的外部交互或状态处理。
            await validate(session, "secret risk")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await validate(session, "secret risk") == "**** risk"
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 event.id，作为当前流程的中间状态或输出数据。
    event.id = 1
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = (await query_statistics(event_db)).json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["summary"]["mask_rate"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["summary"]["actions"] == {action: 1}


# 业务意图：实际网关错误响应保留协议结构、400 状态和双语错误信息。
@pytest.mark.parametrize("language", ["zh-CN", "en"])
@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic_messages"])
@pytest.mark.parametrize(
    "code",
    [
        "CONTENT_MASK_CONFIGURATION_INVALID",
        "CONTENT_MASK_CONTENT_UNSUPPORTED",
        "CONTENT_PROVIDER_MASK_UNSUPPORTED",
    ],
)
def test_gateway_masking_errors_are_localized(language: str, protocol: str, code: str) -> None:
    """实际网关错误响应保留协议结构、400 状态和双语错误信息。"""
    # 调用 set 获取 token，供后续业务分支继续处理。
    token = proxy_api._current_language.set(language)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _error_response 获取 response，供后续业务分支继续处理。
        response = proxy_api._error_response(GatewayError(code, status_code=400), protocol)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 reset 完成当前阶段的外部交互或状态处理。
        proxy_api._current_language.reset(token)
    # 准备 error，作为当前流程的中间状态或输出数据。
    error = json.loads(response.body)["error"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400 and error["code"] == code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert error["message"] != code and ("请求" if language == "zh-CN" else "request") in error["message"].lower()
