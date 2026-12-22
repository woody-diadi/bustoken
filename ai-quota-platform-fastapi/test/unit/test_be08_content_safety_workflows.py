"""Input/output content safety masking, blocking, failure-mode, and audit workflows."""

# 模块说明：实现 test_be08_content_safety_workflows 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 json 依赖，使 test_be08_content_safety_workflows 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_be08_content_safety_workflows 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_be08_content_safety_workflows 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, MagicMock 依赖，使 test_be08_content_safety_workflows 使用标准接口完成其职责
from unittest.mock import AsyncMock, MagicMock

# 装配 Environment 依赖，使 test_be08_content_safety_workflows 使用标准接口完成其职责
from celpy import Environment

# 装配 pytest 依赖，使 test_be08_content_safety_workflows 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.content_safety_v2，避免在本模块复制其规则
from test.unit.content_safety_v2 import enable_deferred_output_validation as enable_deferred_output_validation

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session


# 业务意图：为测试场景构造 方法 policy 所需的输入、状态或替身。
def policy(**values):
    """为测试场景构造 方法 policy 所需的输入、状态或替身。"""
    # 调用 dict 获取 defaults，供后续业务分支继续处理。
    defaults = dict(
        input_validation_enabled=True,
        output_validation_enabled=True,
        max_content_chars=10000,
        regex_enabled=True,
        cel_enabled=False,
        local_llm_enabled=False,
        cloud_enabled=False,
        llm_failure_mode="allow",
        cloud_failure_mode="allow",
        cloud_combine_strategy="or",
        llm_timeout_ms=1000,
        system_prompt=None,
        review_prompt=None,
    )
    # 调用 update 完成当前阶段的外部交互或状态处理。
    defaults.update(values)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**defaults)


# 业务意图：为测试场景构造 方法 rule 所需的输入、状态或替身。
def rule(rule_id, pattern, action, *, replacement="****", rule_type="regex"):
    """为测试场景构造 方法 rule 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=rule_id,
        pattern=pattern,
        action=action,
        replacement=replacement,
        rule_type=rule_type,
        severity="high",
    )


# 业务意图：为测试场景构造 方法 validate 所需的输入、状态或替身。
async def validate(session, value, *, stage="input"):
    """为测试场景构造 方法 validate 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await collect_content_event(
        session, safety.validate_content, session,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="req-1",
        protocol="openai_chat",
        model="gpt-5",
        stage=stage,
        value=value,
    )


# 业务意图：Evaluate explicit rule sets independently of database query order.
async def evaluate(
    value: Any,
    *,
    stage: str,
    active_policy: SimpleNamespace,
    detection: tuple[SimpleNamespace, ...] = (),
    masking: tuple[SimpleNamespace, ...] = (),
    cel: tuple[SimpleNamespace, ...] = (),
) -> safety.ContentSafetyEvaluation:
    """Evaluate explicit rule sets independently of database query order."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await safety.evaluate_content(
        Session(),
        enterprise_id=7,
        protocol="openai_chat",
        model="gpt-5",
        stage=stage,
        value=value,
        policy=active_policy,
        detection_rules=list(detection),
        masking_rules=list(masking),
        cel_rules=list(cel),
    )


# 业务意图：A removable phone number must not reject an otherwise usable payload.
@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["input", "output"])
async def test_masking_precedes_regex_block(stage: str) -> None:
    """A removable phone number must not reject an otherwise usable payload."""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = {"messages": [{"content": "phone 13812345678"}]}
    # 调用 rule 获取 blocker，供后续业务分支继续处理。
    blocker = rule(1, r"\b1[3-9]\d{9}\b", "block")
    # 调用 rule 获取 masker，供后续业务分支继续处理。
    masker = rule(2, r"\b1[3-9]\d{9}\b", "mask", replacement="[phone]")

    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(value, stage=stage, active_policy=policy(), detection=(blocker,), masking=(masker,))

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.decision == "allowed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.output == {"messages": [{"content": "phone [phone]"}]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.matched_paths == ["mask:2"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert value == {"messages": [{"content": "phone 13812345678"}]}
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result((masker,)), Result((blocker,))), scalar=policy())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(session, value, stage=stage) == result.output
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.decision == "allowed" and event.matched_paths == ["mask:2"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "13812345678" not in event.masked_excerpt


# 业务意图：Residual violations must reject without invoking downstream detectors.
@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("blocking_source", ["regex", "cel"])
async def test_rule_block_is_final_after_masking(
    monkeypatch: pytest.MonkeyPatch, stage: str, blocking_source: str
) -> None:
    """Residual violations must reject without invoking downstream detectors."""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(return_value=[(SimpleNamespace(id=4), {"decision": "log"})])
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(return_value=(SimpleNamespace(id="local:5"), {"decision": "mask", "masked_content": "safe"}))
    # 调用 MagicMock 获取 environment，供后续业务分支继续处理。
    environment = MagicMock(wraps=Environment)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("celpy.Environment", environment)
    # 调用 rule 获取 blocker，供后续业务分支继续处理。
    blocker = rule(1, "secret", "block", rule_type="keyword")
    # 调用 rule 获取 masker，供后续业务分支继续处理。
    masker = rule(2, r"\b\d{4}\b", "mask", replacement="####")
    # 调用 SimpleNamespace 获取 cel_rule，供后续业务分支继续处理。
    cel_rule = SimpleNamespace(
        id=3,
        expression='content.contains("secret")',
        severity="high",
        action="block" if blocking_source == "cel" else "log",
    )

    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        {"messages": [{"content": "secret pin 1234"}]},
        stage=stage,
        active_policy=policy(cel_enabled=True, cloud_enabled=True, local_llm_enabled=True),
        detection=(blocker,) if blocking_source == "regex" else (),
        masking=(masker,),
        cel=(cel_rule,),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "block" and result.decision == "rejected"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.output == {"messages": [{"content": "secret pin ####"}]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.matched_paths == ["mask:2", "regex:1" if blocking_source == "regex" else "cel:3"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.sources == ("mask", blocking_source)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.tier == "mixed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.severity == "high"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cloud.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()
    # 根据 blocking_source == 'regex' 选择对应业务分支。
    if blocking_source == "regex":
        # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
        environment.assert_not_called()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_called_once 完成当前阶段的外部交互或状态处理。
        environment.assert_called_once()


# 业务意图：CEL and both model tiers must see all preceding replacements.
@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["input", "output"])
async def test_later_detectors_receive_masked_content(monkeypatch: pytest.MonkeyPatch, stage: str) -> None:
    """CEL and both model tiers must see all preceding replacements."""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(return_value=[(SimpleNamespace(id=4), {"decision": "allow"})])
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(return_value=(SimpleNamespace(id="local:5"), {"decision": "allow"}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 SimpleNamespace 获取 cel_rule，供后续业务分支继续处理。
    cel_rule = SimpleNamespace(
        id=3, expression='content.contains("secret") || content.contains("1234")', severity="high", action="block"
    )

    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        {"messages": [{"content": "secret pin 1234"}]},
        stage=stage,
        active_policy=policy(cel_enabled=True, cloud_enabled=True, local_llm_enabled=True),
        masking=(
            rule(2, r"\b\d{4}\b", "mask", replacement="####"),
            rule(1, "secret", "mask", replacement="[redacted]", rule_type="keyword"),
        ),
        cel=(cel_rule,),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "mask" and result.decision == "allowed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.matched_paths == ["mask:2", "mask:1"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.output == {"messages": [{"content": "[redacted] pin ####"}]}
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    cloud.assert_awaited_once()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    local.assert_awaited_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(cloud.call_args.kwargs["text"]) == result.output
    # 保证内部不变量成立，避免无效状态继续传播。
    assert json.loads(local.call_args.kwargs["text"]) == result.output


# 业务意图：Provider votes still use their configured combination when rules permit.
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("strategy", "decisions", "expected"),
    [
        ("and", ("block", "allow"), "allowed"),
        ("and", ("block", "block"), "rejected"),
        ("or", ("block", "allow"), "rejected"),
        ("or", ("allow", "allow"), "allowed"),
    ],
)
async def test_provider_combination_preserves_configured_semantics(
    monkeypatch: pytest.MonkeyPatch, strategy: str, decisions: tuple[str, str], expected: str
) -> None:
    """Provider votes still use their configured combination when rules permit."""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(
        return_value=[(SimpleNamespace(id=index), {"decision": action}) for index, action in enumerate(decisions)]
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)

    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "ordinary content", stage="input", active_policy=policy(cloud_enabled=True, cloud_combine_strategy=strategy)
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.decision == expected
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    cloud.assert_awaited_once()


# 业务意图：Preview must expose the same masking-first decision as the gateway.
@pytest.mark.asyncio
@pytest.mark.parametrize("residual_violation", [False, True])
async def test_preview_uses_masking_before_blocking(monkeypatch: pytest.MonkeyPatch, residual_violation: bool) -> None:
    """Preview must expose the same masking-first decision as the gateway."""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(return_value=[(SimpleNamespace(id=4), {"decision": "log"})])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 准备 phone_pattern，作为当前流程的中间状态或输出数据。
    phone_pattern = r"\b1[3-9]\d{9}\b"
    # 调用 _clean_workspace 获取 snapshot，供后续业务分支继续处理。
    snapshot = content_safety_api._clean_workspace(
        {
            "policy": {"enabled": True, "cloud_enabled": True},
            "masking_rules": [{"name": "phone", "pattern": phone_pattern, "replacement": "[phone]", "is_active": True}],
            "detection_rules": [
                {"name": "phone", "pattern": phone_pattern, "action": "block", "severity": "high"},
                {"name": "secret", "pattern": "secret", "action": "block", "severity": "high"},
            ],
        }
    )
    # 准备 content，作为当前流程的中间状态或输出数据。
    content = "phone 13812345678" + (" secret" if residual_violation else "")

    # 调用 _run_preview 获取 result，供后续业务分支继续处理。
    result = await content_safety_api._run_preview(Session(), 7, snapshot, "input", "gpt-5", "openai_chat", content)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["decision"] == ("rejected" if residual_violation else "allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["masked_content"] == content.replace("13812345678", "[phone]")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["matched_paths"] == (["mask:-1", "regex:-2"] if residual_violation else ["mask:-1", "provider:4"])
    # 根据 residual_violation 选择对应业务分支。
    if residual_violation:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        cloud.assert_not_awaited()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        cloud.assert_awaited_once()


# 业务意图：验证 方法 test_preprocessing_rules_redact_nested_content_and_write_event 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_preprocessing_rules_redact_nested_content_and_write_event() -> None:
    """验证 方法 test_preprocessing_rules_redact_nested_content_and_write_event 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 rule 获取 regex，供后续业务分支继续处理。
    regex = rule(1, "secret", "mask", replacement="[redacted]", rule_type="keyword")
    # 调用 rule 获取 masker，供后续业务分支继续处理。
    masker = rule(2, r"\b\d{4}\b", "mask", replacement="####")
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result((masker, regex)), Result()), scalar=policy())
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = {"messages": [{"content": "secret pin 1234"}]}
    # 调用 validate 获取 result，供后续业务分支继续处理。
    result = await validate(session, value)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"messages": [{"content": "[redacted] pin ####"}]}
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "mask"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.matched_paths == ["mask:2", "mask:1"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(event.content_hash) == 64


# 业务意图：验证 方法 test_block_rule_rejects_after_persisting_minimal_hash_event 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_block_rule_rejects_after_persisting_minimal_hash_event() -> None:
    """验证 方法 test_block_rule_rejects_after_persisting_minimal_hash_event 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 rule 获取 blocker，供后续业务分支继续处理。
    blocker = rule(3, "blocked phrase", "block", rule_type="keyword")
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result(), Result((blocker,))), scalar=policy())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError, match="content_policy_blocked"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "this contains blocked phrase")
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.decision == "rejected" and event.action == "block"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "this contains" not in event.content_hash


# 业务意图：验证 方法 test_invalid_regex_honors_fail_open_and_fail_closed_policy 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_invalid_regex_honors_fail_open_and_fail_closed_policy() -> None:
    """验证 方法 test_invalid_regex_honors_fail_open_and_fail_closed_policy 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 rule 获取 invalid，供后续业务分支继续处理。
    invalid = rule(4, "[", "block")
    # 调用 Session 获取 open_session，供后续业务分支继续处理。
    open_session = Session((Result(), Result((invalid,))), scalar=policy(llm_failure_mode="allow"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(open_session, "safe") == "safe"

    # 调用 Session 获取 closed_session，供后续业务分支继续处理。
    closed_session = Session((Result(), Result((invalid,))), scalar=policy(llm_failure_mode="block"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError, match="content_rule_invalid"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(closed_session, "safe")


# 业务意图：验证 方法 test_provider_mask_block_combination_and_unavailable_failure_mode 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_provider_mask_block_combination_and_unavailable_failure_mode(monkeypatch) -> None:
    """验证 方法 test_provider_mask_block_combination_and_unavailable_failure_mode 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 configs，作为当前流程的中间状态或输出数据。
    configs = (SimpleNamespace(id=1), SimpleNamespace(id=2))

    # 业务意图：为测试场景构造 方法 decisions 所需的输入、状态或替身。
    async def decisions(*_args, **_kwargs):
        """为测试场景构造 方法 decisions 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [
            (configs[0], {"decision": "block", "severity": "critical"}),
            (configs[1], {"decision": "allow"}),
        ]

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", decisions)
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result(),), scalar=policy(cloud_enabled=True, cloud_combine_strategy="and"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(session, "review me") == "review me"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added[0].matched_paths == ["provider:1"]

    # 业务意图：为测试场景构造 方法 unavailable 所需的输入、状态或替身。
    async def unavailable(*_args, **_kwargs):
        """为测试场景构造 方法 unavailable 所需的输入、状态或替身。"""
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("provider offline")

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", unavailable)
    # 调用 Session 获取 closed，供后续业务分支继续处理。
    closed = Session((Result(),), scalar=policy(cloud_enabled=True, cloud_failure_mode="block"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError, match="content_provider_unavailable"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(closed, "review me")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert closed.added[0].error_code == "content_provider_unavailable"


# 业务意图：验证 方法 test_absent_or_stage_disabled_policy_returns_original_value 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_absent_or_stage_disabled_policy_returns_original_value() -> None:
    """验证 方法 test_absent_or_stage_disabled_policy_returns_original_value 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = {"messages": ["unchanged"]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(Session(scalar=None), value) is value
    # 调用 Session 获取 disabled，供后续业务分支继续处理。
    disabled = Session(scalar=policy(output_validation_enabled=False))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(disabled, value, stage="output") is value
    # 调用 Session 获取 enabled，供后续业务分支继续处理。
    enabled = Session(scalar=policy())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await safety.stream_output_validation_enabled(enabled, enterprise_id=7)


# 业务意图：验证 方法 test_provider_endpoint_rejects_credentials_scheme_and_unapproved_hosts 覆盖的业务场景、约束条件和异常边界。
def test_provider_endpoint_rejects_credentials_scheme_and_unapproved_hosts(monkeypatch) -> None:
    """验证 方法 test_provider_endpoint_rejects_credentials_scheme_and_unapproved_hosts 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety.settings, "CONTENT_SAFETY_ALLOWED_HOSTS", "safety.example.test")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="content_provider_endpoint_invalid"):
        # 调用 _validate_provider_endpoint 完成当前阶段的外部交互或状态处理。
        safety._validate_provider_endpoint("http://safety.example.test")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="content_provider_endpoint_invalid"):
        # 调用 _validate_provider_endpoint 完成当前阶段的外部交互或状态处理。
        safety._validate_provider_endpoint("https://user:secret@safety.example.test")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="content_provider_host_not_allowed"):
        # 调用 _validate_provider_endpoint 完成当前阶段的外部交互或状态处理。
        safety._validate_provider_endpoint("https://other.example.test")


# 业务意图：所有检测器开启时，只有实际命中的来源写入一条事件。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("source", ["mask", "regex", "cel", "cloud", "local_llm"])
async def test_event_source_comes_from_matches_not_enabled_detectors(
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    source: str,
) -> None:
    """所有检测器开启时，只有实际命中的来源写入一条事件。"""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(return_value=[(SimpleNamespace(id=4), {"decision": "log" if source == "cloud" else "allow"})])
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(
        return_value=(SimpleNamespace(id="local:5"), {"decision": "log" if source == "local_llm" else "allow"})
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 准备 masking，作为当前流程的中间状态或输出数据。
    masking = [rule(1, "secret", "mask")] if source == "mask" else []
    # 准备 detection，作为当前流程的中间状态或输出数据。
    detection = [rule(2, "secret", "log")] if source == "regex" else []
    # 准备 cel，作为当前流程的中间状态或输出数据。
    cel = [SimpleNamespace(id=3, expression="true", action="log", severity="high")] if source == "cel" else []
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        (Result(masking), Result(detection), Result(cel)),
        scalar=policy(cel_enabled=True, cloud_enabled=True, local_llm_enabled=True),
    )

    # 调用 validate 完成当前阶段的外部交互或状态处理。
    await validate(session, "secret", stage=stage)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.stage == stage and event.tier == source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["source_version"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["sources"] == [source]
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    cloud.assert_awaited_once()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    local.assert_awaited_once()


# 业务意图：多条同类规则去重，五类命中保留执行顺序和原有最终阻断结果。
@pytest.mark.parametrize("stage", ["input", "output"])
async def test_multiple_sources_are_preserved_in_one_event(monkeypatch: pytest.MonkeyPatch, stage: str) -> None:
    """多条同类规则去重，五类命中保留执行顺序和原有最终阻断结果。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        safety,
        "_provider_decisions",
        AsyncMock(
            return_value=[
                (SimpleNamespace(id=4), {"decision": "log"}),
                (SimpleNamespace(id=6), {"decision": "log"}),
            ]
        ),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        safety,
        "_local_provider_decision",
        AsyncMock(
            return_value=(
                SimpleNamespace(id="local:5"),
                {"decision": "block"},
            )
        ),
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        (
            Result([rule(1, "pin", "mask")]),
            Result([rule(2, "secret", "log"), rule(7, "secret", "log")]),
            Result([SimpleNamespace(id=3, expression="true", action="log", severity="high")]),
        ),
        scalar=policy(cel_enabled=True, cloud_enabled=True, local_llm_enabled=True),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError, match="content_policy_blocked"):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "secret pin", stage=stage)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.tier == "mixed" and event.action == "block"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["sources"] == ["mask", "regex", "cel", "cloud", "local_llm"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["match_count"] == 7


# 业务意图：云端与本地模型错误按实际阶段归因，先前云端命中的来源也保留。
@pytest.mark.parametrize("failure_source", ["cloud", "local_llm"])
@pytest.mark.parametrize("cloud_hit", [False, True])
async def test_provider_error_source_tracks_the_failing_stage(
    monkeypatch: pytest.MonkeyPatch,
    failure_source: str,
    cloud_hit: bool,
) -> None:
    """云端与本地模型错误按实际阶段归因，先前云端命中的来源也保留。"""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(return_value=[(SimpleNamespace(id=4), {"decision": "log" if cloud_hit else "allow"})])
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(return_value=(SimpleNamespace(id="local:5"), {"decision": "allow"}))
    # 调用 RuntimeError 获取 (cloud if failure_source == 'cloud' else local).side_effect，供后续业务分支继续处理。
    (cloud if failure_source == "cloud" else local).side_effect = RuntimeError("synthetic failure")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session((Result(), Result()), scalar=policy(cloud_enabled=True, local_llm_enabled=True))

    # 调用 validate 完成当前阶段的外部交互或状态处理。
    await validate(session, "safe")

    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = ["cloud", "local_llm"] if cloud_hit and failure_source == "local_llm" else [failure_source]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.error_code == "content_provider_unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["sources"] == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.tier == ("mixed" if len(expected) > 1 else failure_source)
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    local.assert_awaited_once()


# 业务意图：本地表达式异常不再统一标成 local。
@pytest.mark.parametrize("source", ["regex", "cel"])
async def test_local_rule_error_keeps_its_specific_source(source: str) -> None:
    """本地表达式异常不再统一标成 local。"""
    # 准备 detection，作为当前流程的中间状态或输出数据。
    detection = [rule(2, "[", "block")] if source == "regex" else []
    # 准备 cel，作为当前流程的中间状态或输出数据。
    cel = [SimpleNamespace(id=3, expression="(", action="block", severity="high")] if source == "cel" else []
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        (Result(), Result(detection), Result(cel)),
        scalar=policy(cel_enabled=True, llm_failure_mode="block"),
    )

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "safe")

    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added[0].tier == source
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added[0].metadata_json["sources"] == [source]
