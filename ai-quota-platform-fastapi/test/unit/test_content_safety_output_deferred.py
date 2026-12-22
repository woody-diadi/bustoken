"""当前发布边界：输出检测停用，旧配置不可恢复；输入和历史审计继续工作。"""

# 模块说明：实现 test_content_safety_output_deferred 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 ContextVar 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 deepcopy 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
from copy import deepcopy

# 装配 json 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 pytest 依赖，使 test_content_safety_output_deferred 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import response as response_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayOrchestrator

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations.content_safety_coverage，避免在本模块复制其规则
from app.domains.integrations.content_safety_coverage import output_validation_available, public_coverage

# 复用真实实现 app.domains.platform.models.cel_rule，避免在本模块复制其规则
from app.domains.platform.models.cel_rule import CelRule

# 复用真实实现 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy

# 复用真实实现 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import evaluate, policy, rule

# 复用真实实现 test.unit.test_be08_live_gateway_stream，避免在本模块复制其规则
from test.unit.test_be08_live_gateway_stream import _admission, _live, _Upstream

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event, query_events


# 准备 MODES，作为当前流程的中间状态或输出数据。
MODES = ("strict", "window", "audit", "legacy-invalid")


# 业务意图：审计明确未执行，既无正文证据，也不伪造检测通过。
@pytest.fixture(autouse=True)
def deferred_events(monkeypatch):
    # 为 deferred_events 准备 events 场景数据
    events = []

    # 定义异步函数 receive，接收 event
    async def receive(event):
        # 通过 events.append 维护 receive 的阶段集合，使后续成员处理基于最新状态
        events.append(event)
        # 将 此分支约定的值 交还调用方，作为 receive 的处理结果
        return True

    # 为 deferred_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(safety.content_integrity, "enqueue_event", receive)
    # 将 events 交还调用方，作为 deferred_events 的处理结果
    return events


async def validate_output(session, value):
    """Exercise the real output path with the handoff captured by deferred_events."""
    return await safety.validate_content(
        session, enterprise_id=7, user_id=9, access_key_id=11, request_id="req-1",
        protocol="openai_chat", model="gpt-5", stage="output", value=value,
    )


def assert_deferred(event) -> None:
    """审计明确未执行，既无正文证据，也不伪造检测通过。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.stage == "output" and event.event_type == "content_validation_skipped"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == "allow" and event.matched_paths == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.content_hash is None and event.masked_excerpt is None
    # 调用 public_coverage 获取 coverage，供后续业务分支继续处理。
    coverage = public_coverage(event.metadata_json)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert coverage["status"] == "skipped" and coverage["reason"] == "output_validation_deferred"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item["status"] == "skipped" and item["rules_checked"] == 0 for item in coverage["detectors"])


# 业务意图：旧库启用全部输出检测；若查询规则、读取正文或调用服务，立即失败。
def guarded_session(monkeypatch: pytest.MonkeyPatch, mode: str, **overrides) -> Session:
    """旧库启用全部输出检测；若查询规则、读取正文或调用服务，立即失败。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert output_validation_available() is False
    # 调用 policy 获取 active，供后续业务分支继续处理。
    active = policy(
        enabled=True,
        active_version=8,
        stream_validation_mode=mode,
        cloud_enabled=True,
        local_llm_enabled=True,
        cel_enabled=True,
        **overrides,
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(scalar=active)
    # 调用 AsyncMock 获取 session.execute，供后续业务分支继续处理。
    session.execute = AsyncMock(side_effect=AssertionError("output must not query detectors"))
    # 为 guarded_session 准备 session.scalar 场景数据
    session.scalar = AsyncMock(side_effect=AssertionError("output must not query policies"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_serialized", Mock(side_effect=AssertionError("output must not inspect content")))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", AsyncMock(side_effect=AssertionError("output service called")))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return session


# 业务意图：所有历史模式和阶段开关都只能直通，检测的配置优先级无法绕过发布边界。
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("configured", [True, False])
async def test_output_ignores_legacy_policy_and_returns_original(
    monkeypatch: pytest.MonkeyPatch, mode: str, configured: bool, deferred_events
) -> None:
    """所有历史模式和阶段开关都只能直通，检测的配置优先级无法绕过发布边界。"""
    # 调用 guarded_session 获取 session，供后续业务分支继续处理。
    session = guarded_session(monkeypatch, mode, output_validation_enabled=configured)
    # 准备 content，作为当前流程的中间状态或输出数据。
    content = {"choices": [{"message": {"content": "SYNTHETIC_SECRET"}}]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate_output(session, content) is content
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(deferred_events) == 1
    # 调用 assert_deferred 完成当前阶段的外部交互或状态处理。
    assert_deferred(deferred_events[0])


# 业务意图：没有策略、旧策略关闭时也给出统一暂停原因。
@pytest.mark.parametrize("active", [None, policy(enabled=False), policy(output_validation_enabled=False)])
async def test_output_always_reports_release_boundary(active, deferred_events) -> None:
    """没有策略、旧策略关闭时也给出统一暂停原因。"""
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(scalar=active)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await validate_output(session, "secret") == "secret"
    # 调用 assert_deferred 完成当前阶段的外部交互或状态处理。
    assert_deferred(deferred_events[0])


# 业务意图：当前发布能力关闭输出后，同一引擎的输入规则照常执行。
@pytest.mark.parametrize("action", ["block", "mask", "log"])
async def test_input_still_enforces_rules(action: str) -> None:
    """当前发布能力关闭输出后，同一引擎的输入规则照常执行。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert output_validation_available() is False
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(
        "secret",
        stage="input",
        active_policy=policy(),
        masking=(rule(1, "secret", action),) if action == "mask" else (),
        detection=(rule(1, "secret", action),) if action != "mask" else (),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == action and result.coverage["status"] == "matched"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.output == ("****" if action == "mask" else "secret")


# 业务意图：经过真实非流式网关边界，旧输出配置也不能拦截或改写响应。
async def test_nonstream_gateway_returns_payload_unchanged(monkeypatch: pytest.MonkeyPatch, deferred_events) -> None:
    """经过真实非流式网关边界，旧输出配置也不能拦截或改写响应。"""
    # 调用 guarded_session 获取 session，供后续业务分支继续处理。
    session = guarded_session(monkeypatch, "strict")

    # 业务意图：仅替换数据库连接，保留实际网关、evaluator 和事件 writer。
    @asynccontextmanager
    async def factory() -> AsyncIterator[Session]:
        """仅替换数据库连接，保留实际网关、evaluator 和事件 writer。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        raise AssertionError("release-disabled output must not open a business session")
        # 向调用方逐项交付 session
        yield session

    # 调用 GatewayOrchestrator 获取 gateway，供后续业务分支继续处理。
    gateway = GatewayOrchestrator({"session_factory": factory})
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {"choices": [{"message": {"content": "secret"}}], "usage": {"total_tokens": 10}}
    # 调用 _validate_output 获取 result，供后续业务分支继续处理。
    result = await gateway._validate_output(
        authenticated=_admission().authenticated,
        request_id="req-output",
        protocol="openai_chat",
        model="test-model",
        payload=payload,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result is payload and session.commits == 0
    # 调用 assert_deferred 完成当前阶段的外部交互或状态处理。
    assert_deferred(deferred_events[0])


@pytest.mark.parametrize("mode", MODES)
async def test_stream_relays_before_upstream_finishes(monkeypatch: pytest.MonkeyPatch, mode: str, deferred_events) -> None:
    """生产流首块立即可见，内容检测停用时不缓冲。"""
    # 调用 guarded_session 获取 session，供后续业务分支继续处理。
    session = guarded_session(monkeypatch, mode)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety.settings, "CONTENT_SAFETY_STREAM_MAX_BYTES", 1)
    # 准备 chunks，作为当前流程的中间状态或输出数据。
    chunks = [b'data: {"choices":[{"delta":{"content":"secret"}}]}\n\n', b"data: [DONE]\n\n"]
    # 准备 client_received，作为当前流程的中间状态或输出数据。
    client_received = False

    # 业务意图：提供实际输出审计及结算使用的连接。
    @asynccontextmanager
    async def factory() -> AsyncIterator[Session]:
        """提供实际输出审计及结算使用的连接。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        raise AssertionError("release-disabled output must not open a business session")
        # 向调用方逐项交付 session
        yield session

    # 业务意图：客户端未收到首块就继续读上游，说明仍在缓冲，直接使测试失败。
    async def upstream_bytes() -> AsyncIterator[bytes]:
        """客户端未收到首块就继续读上游，说明仍在缓冲，直接使测试失败。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield chunks[0]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert client_received, "output detection buffered the stream"
        # 执行当前表达式，保持其副作用和初始化时序。
        yield chunks[1]

    upstream = _Upstream(chunks)
    upstream.iter_bytes = upstream_bytes
    stream, machine, limiter = _live(upstream)
    stream._session_factory = factory
    # 调用 iter_bytes 获取 iterator，供后续业务分支继续处理。
    iterator = stream.iter_bytes()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await iterator.__anext__() == chunks[0]
    # 准备 client_received，作为当前流程的中间状态或输出数据。
    client_received = True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [chunk async for chunk in iterator] == chunks[1:]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(deferred_events) == 1
    # 调用 assert_deferred 完成当前阶段的外部交互或状态处理。
    assert_deferred(deferred_events[0])
    machine.complete_stream_attempt.assert_awaited_once()
    machine.fail_stream_attempt.assert_not_awaited()
    limiter.release.assert_awaited_once()
    assert upstream.closed


# 业务意图：拒绝旧客户端的输出预览，文件不读取、规则和服务不执行。
@pytest.mark.parametrize("kind", ["text", "file"])
@pytest.mark.parametrize("lang", ["zh-CN", "en"])
async def test_output_preview_is_rejected_before_evaluation(
    monkeypatch: pytest.MonkeyPatch, kind: str, lang: str
) -> None:
    """拒绝旧客户端的输出预览，文件不读取、规则和服务不执行。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_active_snapshot", AsyncMock(side_effect=AssertionError("preview loaded workspace")))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_run_preview", AsyncMock(side_effect=AssertionError("output preview ran")))
    # 调用 ContextVar 获取 language，供后续业务分支继续处理。
    language = ContextVar("preview_language", default=lang)
    # 调用 set 完成当前阶段的外部交互或状态处理。
    language.set(lang)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(response_api, "_current_language", language)
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(enterprise_id=7, is_admin=lambda: False)
    # 根据 kind == 'text' 选择对应业务分支。
    if kind == "text":
        # 调用 preview_text 获取 response，供后续业务分支继续处理。
        response = await api.preview_text(api.TextPreviewRequest(stage="output", content="secret"), Session(), user)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 SimpleNamespace 获取 file，供后续业务分支继续处理。
        file = SimpleNamespace(read=AsyncMock(side_effect=AssertionError("output preview read file")))
        # 调用 preview_file 获取 response，供后续业务分支继续处理。
        response = await api.preview_file(file=file, stage="output", enterprise_id=7, db=Session(), current_user=user)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 400 and b"CONTENT_OUTPUT_VALIDATION_DEFERRED" in response.body
    # 准备 message，作为当前流程的中间状态或输出数据。
    message = json.loads(response.body)["message"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert message == (
        "输出检测已暂停，相关能力延期至 V2；当前仅支持输入检测预览。"
        if lang == "zh-CN"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "Output detection is deferred to V2. Only input detection previews are currently available."
    )


# 业务意图：真实数据库读旧稿、保存、发布和回滚都关闭输出；历史快照保持原样。
async def test_old_snapshots_cannot_reenable_output(event_db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    """真实数据库读旧稿、保存、发布和回滚都关闭输出；历史快照保持原样。"""
    # 调用 connection 获取 connection，供后续业务分支继续处理。
    connection = await event_db.connection()
    # 调用 run_sync 完成当前阶段的外部交互或状态处理。
    await connection.run_sync(lambda conn: conn.connection.create_function("CHAR_LENGTH", 1, len))
    # 遍历 (ContentSafetyPolicy, ContentDetectionRule, MaskingRule, CelRule, Conte…，逐项执行当前集合的处理逻辑。
    for model in (ContentSafetyPolicy, ContentDetectionRule, MaskingRule, CelRule, ContentSafetyProviderConfig):
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await connection.run_sync(model.__table__.create)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", AsyncMock())
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_publish_invalidation", AsyncMock(return_value=None))
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(enterprise_id=7, is_admin=lambda: False)
    # 准备 old，作为当前流程的中间状态或输出数据。
    old = {
        "policy": {**api._default_policy(), "enabled": True, "output_validation_enabled": True},
        "detection_rules": [],
        "masking_rules": [],
        "cel_rules": [],
        "providers": [],
    }
    # 调用 ContentSafetyPolicy 获取 saved，供后续业务分支继续处理。
    saved = ContentSafetyPolicy(
        enterprise_id=7,
        **old["policy"],
        active_version=1,
        cache_version=1,
        draft_snapshot=deepcopy(old),
        version_history=[{"version": 1, "snapshot": deepcopy(old)}],
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(saved)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 get_workspace 获取 response，供后续业务分支继续处理。
    response = await api.get_workspace(7, event_db, user)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = json.loads(response.body)["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["active"]["policy"]["output_validation_enabled"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["draft"]["policy"]["output_validation_enabled"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["diff"] == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert saved.output_validation_enabled is True and saved.draft_snapshot == old
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["history"][0]["snapshot"] == old
    # 调用 publish_workspace 获取 published，供后续业务分支继续处理。
    published = await api.publish_workspace(
        api.PublishRequest(expected_active_version=1, comment="publish old draft"), "old-draft", event_db, user
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert published.status_code == 200 and saved.output_validation_enabled is False
    # 调用 update_workspace 获取 updated，供后续业务分支继续处理。
    updated = await api.update_workspace(
        api.WorkspaceUpdate(expected_draft_revision=0, workspace=old, comment="try enable"), event_db, user
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert updated.status_code == 200 and saved.draft_snapshot["policy"]["output_validation_enabled"] is False
    # 调用 rollback_workspace 获取 rolled，供后续业务分支继续处理。
    rolled = await api.rollback_workspace(
        api.RollbackRequest(target_version=1, expected_active_version=2, comment="restore old version"), event_db, user
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rolled.status_code == 200 and saved.output_validation_enabled is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert saved.published_snapshot["policy"]["output_validation_enabled"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert saved.version_history[0]["snapshot"] == old
    # 保证内部不变量成立，避免无效状态继续传播。
    assert api._default_policy()["output_validation_enabled"] is False


# 业务意图：停用新检测不能删除、屏蔽或重写既有输出审计证据。
async def test_historical_output_events_remain_queryable(event_db: AsyncSession) -> None:
    """停用新检测不能删除、屏蔽或重写既有输出审计证据。"""
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(private_event(1, 7, "output", "block"))
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={"stage": "output"})
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = response.json()["data"]["items"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(items) == 1 and items[0]["stage"] == "output" and items[0]["action"] == "block"
