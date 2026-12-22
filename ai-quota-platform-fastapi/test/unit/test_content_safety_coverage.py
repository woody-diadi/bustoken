"""BUG-07：真实评估/事件/查询链路中的正常放行、执行失败、跳过及统计口径。"""

# 模块说明：实现 test_content_safety_coverage 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager, suppress 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
from contextlib import asynccontextmanager, suppress

# 装配 UTC, datetime 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_coverage 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations.content_safety_coverage，避免在本模块复制其规则
from app.domains.integrations.content_safety_coverage import public_coverage

# 复用真实实现 test.unit.content_safety_v2，避免在本模块复制其规则
from test.support.content_events import event_collector
from test.unit.content_safety_v2 import enable_deferred_output_validation as enable_deferred_output_validation

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy, rule, validate

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import _live, _Upstream

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import PRIVATE_CONTENT, private_event, query_events

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import cloud_config, cloud_transport, local_adapter


# 业务意图：只替换规则和配置查询，保留实际规则、模型调用及 writer 代码。
def evaluation_session(
    *, source: str = "regex", pattern: str = "secret", action: str = "block", **overrides: Any
) -> Session:
    """只替换规则和配置查询，保留实际规则、模型调用及 writer 代码。"""
    # 调用 policy 获取 active，供后续业务分支继续处理。
    active = policy(
        id=4,
        active_version=9,
        enabled=True,
        regex_enabled=source == "regex",
        cel_enabled=source == "cel",
        cloud_enabled=source == "cloud",
        local_llm_enabled=source == "local_llm",
        local_account_pool_id=3,
        local_collection_id=4,
        llm_max_tokens=128,
        llm_temperature=0.0,
    )
    # 准备 active.system_prompt，作为当前流程的中间状态或输出数据。
    active.system_prompt = "synthetic system"
    # 准备 active.review_prompt，作为当前流程的中间状态或输出数据。
    active.review_prompt = "{{stage}} {{message}}"
    # 调用 update 完成当前阶段的外部交互或状态处理。
    active.__dict__.update(overrides)
    # 准备 responses，作为当前流程的中间状态或输出数据。
    responses = [Result([rule(1, pattern, "mask")] if source == "mask" else [])]
    # 根据 active.regex_enabled 选择对应业务分支。
    if active.regex_enabled:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        responses.append(Result([rule(2, pattern, action)] if source == "regex" else []))
    # 根据 active.cel_enabled 选择对应业务分支。
    if active.cel_enabled:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        responses.append(Result([SimpleNamespace(id=3, expression=pattern, action=action, severity="high")]))
    # 根据 active.cloud_enabled or active.local_llm_enabled 选择对应业务分支。
    if active.cloud_enabled or active.local_llm_enabled:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        responses.append(Result([cloud_config()] if active.cloud_enabled else []))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Session(responses, scalar=active)


# 业务意图：按来源索引已落库的摘要，不依赖来源执行顺序断言。
def detectors(event: Any) -> dict[str, Any]:
    """按来源索引已落库的摘要，不依赖来源执行顺序断言。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {item["source"]: item for item in event.metadata_json["coverage"]["detectors"]}


# 业务意图：所有检测类型正常通过均可追溯，同时公开执行来源与命中来源保持独立。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("source", ["mask", "regex", "cel", "cloud", "local_llm"])
async def test_clean_pass_survives_writer_database_and_api(
    event_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, source: str, stage: str
) -> None:
    """所有检测类型正常通过均可追溯，同时公开执行来源与命中来源保持独立。"""
    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"decision": "allow", "reason": PRIVATE_CONTENT})
    )
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": json.dumps({"decision": "allow", "sensitive": False})})
    # 调用 evaluation_session 获取 session，供后续业务分支继续处理。
    session = evaluation_session(source=source, pattern="false" if source == "cel" else "absent")
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = {"messages": [{"content": PRIVATE_CONTENT}]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(session, value, stage=stage) is value
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "allow" and event.event_type == "content_validation_passed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.masked_excerpt is None and event.content_hash and event.matched_paths == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert detectors(event)[source]["status"] == "passed"
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})
    # 准备 row，作为当前流程的中间状态或输出数据。
    row = response.json()["data"]["items"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row["coverage"]["status"] == "passed" and row["coverage"]["policy_version"] == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row["coverage"]["policy_id"] == 4 and row["sources"] == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row["stage"] == stage and PRIVATE_CONTENT not in response.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "response_json" not in response.text and "metadata_json" not in response.text


# 业务意图：策略和阶段关闭可区分，并且不执行规则或服务查询。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("reason", ["policy_missing", "policy_disabled", "stage_disabled"])
async def test_disabled_stages_are_explicit_skips(stage: str, reason: str) -> None:
    """策略和阶段关闭可区分，并且不执行规则或服务查询。"""
    # 准备 active，作为当前流程的中间状态或输出数据。
    active = (
        None
        if reason == "policy_missing"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else policy(
            enabled=reason != "policy_disabled",
            active_version=6,
            **{f"{stage}_validation_enabled": reason != "stage_disabled"},
        )
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(scalar=active)
    # 调用 AsyncMock 获取 session.execute，供后续业务分支继续处理。
    session.execute = AsyncMock(side_effect=[Result()] if stage == "input" else AssertionError("disabled output"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate(session, "unchanged", stage=stage) == "unchanged"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.event_type == "content_validation_skipped"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["reason"] == reason
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["status"] == "skipped" for item in detectors(event).values())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.masked_excerpt is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.execute.await_count == (1 if stage == "input" else 0)


# 业务意图：开关启用并不证明执行过检测；未启用/阶段不符的规则不会增加尝试数。
async def test_enabled_without_applicable_rules_or_providers_is_not_a_pass() -> None:
    """开关启用并不证明执行过检测；未启用/阶段不符的规则不会增加尝试数。"""
    # 调用 rule 获取 disabled_mask，供后续业务分支继续处理。
    disabled_mask = rule(1, "secret", "mask")
    # 准备 disabled_mask.is_active，作为当前流程的中间状态或输出数据。
    disabled_mask.is_active = False
    # 调用 rule 获取 other_stage，供后续业务分支继续处理。
    other_stage = rule(2, "secret", "block")
    # 准备 other_stage.scope，作为当前流程的中间状态或输出数据。
    other_stage.scope = "output"
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        [Result([disabled_mask]), Result([other_stage]), Result()],
        scalar=policy(cloud_enabled=True),
    )
    # 调用 validate 完成当前阶段的外部交互或状态处理。
    await validate(session, "secret", stage="input")
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "allow" and event.metadata_json["coverage"]["reason"] == "no_detectors"
    # 调用 detectors 获取 items，供后续业务分支继续处理。
    items = detectors(event)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items["mask"]["reason"] == items["regex"]["reason"] == "no_rules"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items["cloud"]["reason"] == "no_providers"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["rules_checked"] == 0 for item in items.values())


# 业务意图：非法规则继续/阻断均有异常摘要，包括此前无 matched_paths 的失败放行。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("source", ["mask", "regex", "cel"])
@pytest.mark.parametrize("failure_mode", ["allow", "block"])
async def test_rule_errors_are_not_reported_as_clean_passes(stage: str, source: str, failure_mode: str) -> None:
    """非法规则继续/阻断均有异常摘要，包括此前无 matched_paths 的失败放行。"""
    # 调用 evaluation_session 获取 session，供后续业务分支继续处理。
    session = evaluation_session(source=source, pattern="[", llm_failure_mode=failure_mode)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with suppress(safety.ContentSafetyRejectedError):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "ordinary", stage=stage)
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.event_type == "content_validation_error"
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = detectors(event)[source]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["status"] == "error" and item["rules_checked"] == item["rules_failed"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == ("block" if failure_mode == "block" or source == "mask" else "allow")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["failure_modes"]["local_llm"] == failure_mode


# 业务意图：本地已拦截时保留命中和跳过摘要，不为了记录执行情况继续调用后续服务。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("source", ["regex", "cel"])
async def test_early_block_records_unexecuted_detectors(
    monkeypatch: pytest.MonkeyPatch, stage: str, source: str
) -> None:
    """本地已拦截时保留命中和跳过摘要，不为了记录执行情况继续调用后续服务。"""
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock(side_effect=AssertionError("must not call cloud"))
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock(side_effect=AssertionError("must not call local model"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 evaluation_session 获取 session，供后续业务分支继续处理。
    session = evaluation_session(
        source=source,
        pattern="true" if source == "cel" else "secret",
        cloud_enabled=True,
        local_llm_enabled=True,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "secret", stage=stage)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.event_type == "content_policy_match" and detectors(event)[source]["status"] == "matched"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert detectors(event)["cloud"]["reason"] == detectors(event)["local_llm"]["reason"] == "blocked"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cloud.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()


# 业务意图：多服务的执行摘要保留已完成项和失败项，未调用的本地模型有明确原因。
async def test_provider_error_preserves_attempts_and_skipped_later_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """多服务的执行摘要保留已完成项和失败项，未调用的本地模型有明确原因。"""

    # 业务意图：首服务通过，第二个服务网络超时。
    def handler(request: httpx.Request) -> httpx.Response:
        """首服务通过，第二个服务网络超时。"""
        # 根据 request.url.path == '/8' 选择对应业务分支。
        if request.url.path == "/8":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise httpx.ReadTimeout("synthetic failure")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return httpx.Response(200, json={"decision": "allow"})

    # 调用 cloud_transport 完成当前阶段的外部交互或状态处理。
    cloud_transport(monkeypatch, handler)
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        [Result(), Result(), Result([cloud_config(7), cloud_config(8)])],
        scalar=policy(cloud_enabled=True, local_llm_enabled=True, active_version=9, cloud_failure_mode="block"),
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(safety.ContentSafetyRejectedError):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "ordinary")
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 调用 detectors 获取 items，供后续业务分支继续处理。
    items = detectors(event)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "block"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.event_type == "content_validation_error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["status"] for item in items["cloud"]["services"]] == ["passed", "error"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["provider_id"] for item in items["cloud"]["services"]] == [7, 8]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert items["local_llm"]["reason"] == "blocked"


# 业务意图：真实 LiveGatewayStream 从配置查询到事件提交，正常字节边界及结算不变。
@pytest.mark.parametrize("reason", ["policy_missing", "policy_disabled", "stage_disabled", None])
async def test_live_stream_records_disabled_and_clean_stages(monkeypatch, reason: str | None) -> None:
    """真实 LiveGatewayStream 从配置查询到事件提交，正常字节边界及结算不变。"""
    # 调用 evaluation_session 获取 session，供后续业务分支继续处理。
    session = evaluation_session(pattern="absent")
    # 根据 reason == 'policy_missing' 选择对应业务分支。
    if reason == "policy_missing":
        # 准备 session.scalar_value，作为当前流程的中间状态或输出数据。
        session.scalar_value = None
    # 根据 reason == 'policy_disabled' 选择对应业务分支。
    elif reason == "policy_disabled":
        # 准备 session.scalar_value.enabled，作为当前流程的中间状态或输出数据。
        session.scalar_value.enabled = False
    # 根据 reason == 'stage_disabled' 选择对应业务分支。
    elif reason == "stage_disabled":
        # 准备 session.scalar_value.output_validation_enabled，作为当前流程的中间状态或输出数据。
        session.scalar_value.output_validation_enabled = False

    # 业务意图：流式读取配置和输出检测使用同一个可检查的合成会话。
    @asynccontextmanager
    async def factory() -> AsyncIterator[Session]:
        """流式读取配置和输出检测使用同一个可检查的合成会话。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield session

    # 准备 chunks，作为当前流程的中间状态或输出数据。
    chunks = [b"data: safe\n\n", b"data: [DONE]\n\n"]
    # 调用 _live 获取 (stream, machine, _)，供后续业务分支继续处理。
    stream, machine, _ = _live(_Upstream(chunks))
    # 准备 stream._session_factory，作为当前流程的中间状态或输出数据。
    stream._session_factory = factory
    monkeypatch.setattr(safety.content_integrity, "enqueue_event", event_collector(session))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [chunk async for chunk in stream.iter_bytes()] == chunks
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1 and session.commits == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.request_id == "req-1" and event.stage == "output"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["reason"] == reason
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["status"] == ("skipped" if reason else "passed")
    # 根据 reason 选择对应业务分支。
    if reason:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.content_hash is None
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    machine.complete_stream_attempt.assert_awaited_once()


# 业务意图：超限和传输中断各自留一条未检测记录，不误报已通过。
@pytest.mark.parametrize("interrupted", [False, True])
async def test_stream_cannot_finish_detection_records_skip(monkeypatch: pytest.MonkeyPatch, interrupted: bool) -> None:
    """超限和传输中断各自留一条未检测记录，不误报已通过。"""
    # 调用 evaluation_session 获取 session，供后续业务分支继续处理。
    session = evaluation_session()

    # 业务意图：提供实际事件 writer 所需的模拟数据库接口。
    @asynccontextmanager
    async def factory() -> AsyncIterator[Session]:
        """提供实际事件 writer 所需的模拟数据库接口。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield session

    # 调用 _live 获取 (stream, _, _)，供后续业务分支继续处理。
    stream, _, _ = _live(_Upstream([b"data: large\n\n"]))
    # 准备 stream._session_factory，作为当前流程的中间状态或输出数据。
    stream._session_factory = factory
    monkeypatch.setattr(safety.content_integrity, "enqueue_event", event_collector(session))
    # 根据 interrupted 选择对应业务分支。
    if interrupted:
        # 业务意图：收到一段字节后，上游在聚合完成前断开。
        async def broken() -> AsyncIterator[bytes]:
            """收到一段字节后，上游在聚合完成前断开。"""
            # 执行当前表达式，保持其副作用和初始化时序。
            yield b"partial"
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("synthetic interrupted")

        # 准备 stream._relay_chunks，作为当前流程的中间状态或输出数据。
        stream._relay_chunks = broken
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(RuntimeError, match="synthetic interrupted"):
            # 准备 _，作为当前流程的中间状态或输出数据。
            _ = [chunk async for chunk in stream.iter_bytes()]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(safety.settings, "CONTENT_SAFETY_STREAM_MAX_BYTES", 1)
        # 调用 join 获取 output，供后续业务分支继续处理。
        output = b"".join([chunk async for chunk in stream.iter_bytes()])
        # 保证内部不变量成立，避免无效状态继续传播。
        assert b"content_stream_too_large" in output and b"data: large" not in output
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1 and session.commits == 1
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["reason"] == ("stream_interrupted" if interrupted else "stream_too_large")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.metadata_json["coverage"]["status"] == "skipped"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.content_hash is None and event.masked_excerpt is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.decision == (None if interrupted else "rejected")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == ("log" if interrupted else "block")


# 业务意图：通过真实 ASGI 统计路由验证 SQL 聚合和企业边界。
async def query_statistics(db: AsyncSession, *, admin: bool = False, enterprise_id: int = 7) -> httpx.Response:
    """通过真实 ASGI 统计路由验证 SQL 聚合和企业边界。"""
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)

    # 业务意图：提供隔离的事件数据库。
    async def database() -> AsyncIterator[AsyncSession]:
        """提供隔离的事件数据库。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield db

    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = database
    # 准备 application.dependency_overrides[api.require_admin_or_enter…，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.require_admin_or_enterprise_owner] = lambda: SimpleNamespace(
        enterprise_id=7,
        is_admin=lambda: admin,
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await client.get("/api/v1/content-safety/statistics", params={"enterprise_id": enterprise_id})


# 业务意图：100 次检测中 5 次拦截应为 5%；跳过和未知记录不混入分母或趋势。
@pytest.mark.parametrize("admin", [False, True])
async def test_statistics_include_passes_exclude_skips_and_historical_unknown(
    event_db: AsyncSession, admin: bool
) -> None:
    """100 次检测中 5 次拦截应为 5%；跳过和未知记录不混入分母或趋势。"""
    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = []
    # 遍历 range(100)，逐项执行当前集合的处理逻辑。
    for index in range(100):
        # 调用 evaluation_session 获取 session，供后续业务分支继续处理。
        session = evaluation_session(pattern="secret")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with suppress(safety.ContentSafetyRejectedError):
            # 调用 validate 完成当前阶段的外部交互或状态处理。
            await validate(session, "secret" if index < 5 else "ordinary")
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        rows.extend(session.added)
    # 遍历 range(3)，逐项执行当前集合的处理逻辑。
    for _ in range(3):
        # 调用 Session 获取 session，供后续业务分支继续处理。
        session = Session(scalar=None)
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "ordinary")
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        rows.extend(session.added)
    # 调用 private_event 获取 historical，供后续业务分支继续处理。
    historical = private_event(104, 7, "input", "block")
    # 调用 replace 获取 historical.created_at，供后续业务分支继续处理。
    historical.created_at = datetime.now(UTC).replace(tzinfo=None)
    # 调用 append 完成当前阶段的外部交互或状态处理。
    rows.append(historical)
    # 调用 private_event 获取 outside，供后续业务分支继续处理。
    outside = private_event(105, 8, "input", "block")
    # 准备 outside.created_at，作为当前流程的中间状态或输出数据。
    outside.created_at = historical.created_at
    # 调用 append 完成当前阶段的外部交互或状态处理。
    rows.append(outside)
    # 遍历 enumerate(rows, 1)，逐项执行当前集合的处理逻辑。
    for index, row in enumerate(rows, 1):
        # 准备 row.id，作为当前流程的中间状态或输出数据。
        row.id = index
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(row)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_statistics 获取 response，供后续业务分支继续处理。
    response = await query_statistics(event_db, admin=admin, enterprise_id=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["summary"] == {
        "total": 104,
        "detected": 100,
        "skipped": 3,
        "unknown": 1,
        "block_rate": 0.05,
        "mask_rate": 0.0,
        "actions": {"allow": 95, "block": 5},
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(row["count"] for row in data["trend"]) == 100
    # 保证内部不变量成立，避免无效状态继续传播。
    assert {item["rule"]: item["count"] for item in data["rule_ranking"]}["regex:2"] == 6


# 业务意图：空事件和全部跳过均不产生检测次数、动作趋势或除零错误。
@pytest.mark.parametrize("count", [0, 2])
async def test_statistics_without_actual_checks_has_no_detection_denominator(
    event_db: AsyncSession, count: int
) -> None:
    """空事件和全部跳过均不产生检测次数、动作趋势或除零错误。"""
    # 遍历 range(count)，逐项执行当前集合的处理逻辑。
    for index in range(count):
        # 调用 Session 获取 session，供后续业务分支继续处理。
        session = Session(scalar=None)
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        await validate(session, "ordinary")
        # 准备 event，作为当前流程的中间状态或输出数据。
        event = session.added[0]
        # 准备 event.id，作为当前流程的中间状态或输出数据。
        event.id = index + 1
        # 调用 add 完成当前阶段的外部交互或状态处理。
        event_db.add(event)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_statistics 获取 response，供后续业务分支继续处理。
    response = await query_statistics(event_db)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["summary"] == {
        "total": count,
        "detected": 0,
        "skipped": count,
        "unknown": 0,
        "block_rate": 0,
        "mask_rate": 0,
        "actions": {},
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["trend"] == []


# 业务意图：历史缺失和错误版本均不能推断执行记录。
@pytest.mark.parametrize("invalid", [None, [], "private", True, {"version": True}, {"version": 2}])
def test_missing_and_unsupported_coverage_is_unknown(invalid: Any) -> None:
    """历史缺失和错误版本均不能推断执行记录。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert public_coverage({"coverage": invalid})["status"] == "unknown"


# 业务意图：新增摘要不能重新打开 BUG-02 的 metadata、正文和原始响应泄露。
async def test_coverage_public_fields_are_strictly_allowlisted(event_db: AsyncSession) -> None:
    """新增摘要不能重新打开 BUG-02 的 metadata、正文和原始响应泄露。"""
    # 调用 private_event 获取 row，供后续业务分支继续处理。
    row = private_event(1, 7, "input", "allow")
    # 准备 row.metadata_json，作为当前流程的中间状态或输出数据。
    row.metadata_json = {
        "coverage": {
            "version": 1,
            "status": PRIVATE_CONTENT,
            "reason": {"raw": PRIVATE_CONTENT},
            "policy_id": PRIVATE_CONTENT,
            "policy_version": PRIVATE_CONTENT,
            "failure_modes": {"cloud": PRIVATE_CONTENT, "local_llm": [PRIVATE_CONTENT]},
            "raw": PRIVATE_CONTENT,
            "detectors": [
                {
                    "source": "regex",
                    "status": "error",
                    "reason": PRIVATE_CONTENT,
                    "rules_checked": PRIVATE_CONTENT,
                    "rules_failed": [],
                    "latency_ms": {"raw": PRIVATE_CONTENT},
                    "services": [
                        {"provider_id": PRIVATE_CONTENT, "status": PRIVATE_CONTENT, "response": PRIVATE_CONTENT}
                    ],
                },
                {"source": PRIVATE_CONTENT},
            ],
        }
    }
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(row)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200 and PRIVATE_CONTENT not in response.text
    # 准备 clean，作为当前流程的中间状态或输出数据。
    clean = response.json()["data"]["items"][0]["coverage"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert clean["status"] == "unknown" and clean["policy_version"] is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(clean["detectors"]) == 1 and clean["detectors"][0]["source"] == "regex"
