"""BUG-17：真实引擎、预览、代理和事件存储的完整内容与超限拒绝契约。"""

# 模块说明：实现 test_content_safety_input_limits 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_content_safety_input_limits 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 hashlib 依赖，使 test_content_safety_input_limits 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_content_safety_input_limits 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_input_limits 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_input_limits 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_content_safety_input_limits 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_input_limits 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_admission as admission

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

# 复用真实实现 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import ContentSafetyPolicy
from test.support.content_events import collect_content_event

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import rule

# 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
from test.unit.test_be08_gateway_admission_acceptance import Factory, Session, common

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Session as PreviewSession

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import event_db as event_db

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import query_events

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db as audit_db

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import rows


# 业务意图：独立计算契约中的完整紧凑 JSON，不调用生产序列化辅助函数。
def serialized(value: Any) -> str:
    """独立计算契约中的完整紧凑 JSON，不调用生产序列化辅助函数。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# 业务意图：直接执行真实引擎，只替换策略和规则来源，禁止访问外部配置数据库。
async def evaluate(value: Any, **changes: Any) -> safety.ContentSafetyEvaluation:
    """直接执行真实引擎，只替换策略和规则来源，禁止访问外部配置数据库。"""
    # 调用 SimpleNamespace 获取 active，供后续业务分支继续处理。
    active = SimpleNamespace(**{**api._default_policy(), "enabled": True, **changes})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await safety.evaluate_content(
        None,
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic",
        stage="input",
        value=value,
        policy=active,
        detection_rules=[rule(1, "TAIL_MARKER", "block")],
        masking_rules=[],
        cel_rules=[],
    )


# 业务意图：低于/等于上限必须检测全文；超限必须拒绝，JSON 结构和转义计入字符数。
@pytest.mark.parametrize("value", ["中😀\nTAIL_MARKER", {"messages": [{"content": "中😀\nTAIL_MARKER"}]}])
@pytest.mark.parametrize("extra", [-1, 0, 1])
async def test_serialized_unicode_boundaries(value: Any, extra: int) -> None:
    """低于/等于上限必须检测全文；超限必须拒绝，JSON 结构和转义计入字符数。"""
    # 调用 serialized 获取 text，供后续业务分支继续处理。
    text = serialized(value)
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(value, max_content_chars=len(text) + extra)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.content_hash == hashlib.sha256(text.encode()).hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.decision == "rejected"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["content_size"]["current_chars"] == len(text)
    # 根据 extra < 0 选择对应业务分支。
    if extra < 0:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.error_code == "CONTENT_INPUT_TOO_LARGE"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.output is None and result.matched_paths == []
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.coverage["status"] == "skipped"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert all(item["rules_checked"] == 0 for item in result.coverage["detectors"])
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result.error_code is None and result.matched_paths == ["regex:1"]


# 业务意图：百万默认值可扫描旧十万边界后的规则，模型与工作区默认一致。
async def test_default_accepts_and_detects_beyond_old_cutoff() -> None:
    """百万默认值可扫描旧十万边界后的规则，模型与工作区默认一致。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ContentSafetyPolicy.__table__.c.max_content_chars.default.arg == 1_000_000
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate("a" * 150_000 + "TAIL_MARKER")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.error_code is None and result.matched_paths == ["regex:1"]
    # 调用 evaluate 获取 clean，供后续业务分支继续处理。
    clean = await evaluate("a" * 999_998)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert clean.action == "allow" and clean.coverage["content_size"]["current_chars"] == 1_000_000


# 业务意图：超限在规则编译及任何审核调用前拒绝；前缀相同不能抹除不同尾部。
async def test_oversize_stops_all_detectors_and_hashes_different_tails(monkeypatch: pytest.MonkeyPatch) -> None:
    """超限在规则编译及任何审核调用前拒绝；前缀相同不能抹除不同尾部。"""
    # 准备 (compiled, cloud, local)，作为当前流程的中间状态或输出数据。
    compiled, cloud, local = Mock(), AsyncMock(), AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_compiled", compiled)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 准备 results，作为当前流程的中间状态或输出数据。
    results = [
        await evaluate("a" * 1_000_000 + tail, cloud_enabled=True, local_llm_enabled=True)
        for tail in ("TAIL_MARKER", "different")
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(item.error_code == "CONTENT_INPUT_TOO_LARGE" for item in results)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert results[0].content_hash != results[1].content_hash
    # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
    compiled.assert_not_called()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cloud.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()


# 业务意图：脱敏结果变长时明确拒绝，保留已执行证据，不截取后继续。
async def test_expanding_replacements_recheck_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """脱敏结果变长时明确拒绝，保留已执行证据，不截取后继续。"""
    # 调用 SimpleNamespace 获取 active，供后续业务分支继续处理。
    active = SimpleNamespace(
        **{
            **api._default_policy(),
            "enabled": True,
            "max_content_chars": 32,
            "cloud_enabled": True,
            "local_llm_enabled": True,
        }
    )
    # 调用 rule 获取 replacement，供后续业务分支继续处理。
    replacement = rule(2, "x", "mask", replacement="z" * 40)
    # 调用 AsyncMock 获取 cloud，供后续业务分支继续处理。
    cloud = AsyncMock()
    # 调用 AsyncMock 获取 local，供后续业务分支继续处理。
    local = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_provider_decisions", cloud)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(safety, "_local_provider_decision", local)
    # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
    result = await safety.evaluate_content(
        None,
        enterprise_id=7,
        protocol="openai_chat",
        model="synthetic",
        stage="input",
        value="x",
        policy=active,
        detection_rules=[],
        masking_rules=[replacement],
        cel_rules=[],
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.error_code == "CONTENT_INPUT_TOO_LARGE" and result.output is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.primary_rule is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.content_hash == hashlib.sha256(serialized("x").encode()).hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["content_size"] == {"input_chars": 3, "current_chars": 42, "max_chars": 32}
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    cloud.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["status"] == "error"
    # 准备 detector，作为当前流程的中间状态或输出数据。
    detector = result.coverage["detectors"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert detector["rules_checked"] == 1 and detector["status"] == "matched"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    local.assert_not_awaited()


# 业务意图：配置入口及运行时都拒绝非法上限，布尔或负数不能制造空扫描。
@pytest.mark.parametrize("limit", [0, -1, True, None, 1.5, "1000000", 1_000_001])
async def test_invalid_limit_cannot_disable_guard(limit: Any) -> None:
    """配置入口及运行时都拒绝非法上限，布尔或负数不能制造空扫描。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="CONTENT_MAX_CHARS_INVALID"):
        # 调用 _clean_workspace 完成当前阶段的外部交互或状态处理。
        api._clean_workspace({"policy": {"max_content_chars": limit}})
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate("a", max_content_chars=limit)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "block" and result.error_code == "CONTENT_MAX_CHARS_INVALID"


# 业务意图：关闭输入检测不新增长度阻断，仍准确标记未执行。
@pytest.mark.parametrize("switch", ["enabled", "input_validation_enabled"])
async def test_disabled_input_keeps_explicit_skip(switch: str) -> None:
    """关闭输入检测不新增长度阻断，仍准确标记未执行。"""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = "a" * 65
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(value, max_content_chars=64, **{switch: False})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.action == "allow" and result.output == value
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.coverage["status"] == "skipped"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.content_hash is None  # No inspection fingerprint when all content processing is disabled.


# 业务意图：通过真实 ASGI 预览路由验证选定版本、上传解码与错误响应。
async def preview_request(
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    version: str,
    value: str,
    maximum: int,
) -> httpx.Response:
    """通过真实 ASGI 预览路由验证选定版本、上传解码与错误响应。"""
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)
    # 调用 PreviewSession 获取 session，供后续业务分支继续处理。
    session = PreviewSession()

    # 业务意图：提供隔离会话，预览只写模拟管理审计。
    async def database() -> AsyncIterator[PreviewSession]:
        """提供隔离会话，预览只写模拟管理审计。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield session

    # 调用 _clean_workspace 获取 active，供后续业务分支继续处理。
    active = api._clean_workspace(
        {"policy": {"enabled": True, "max_content_chars": maximum if version == "active" else 1}}
    )
    # 调用 _clean_workspace 获取 draft，供后续业务分支继续处理。
    draft = api._clean_workspace(
        {"policy": {"enabled": True, "max_content_chars": maximum if version == "draft" else 1}}
    )
    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = database
    # 准备 application.dependency_overrides[api.require_admin_or_enter…，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.require_admin_or_enterprise_owner] = lambda: SimpleNamespace(
        id=9,
        enterprise_id=7,
        is_admin=lambda: False,
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        api, "_active_snapshot", AsyncMock(return_value=(SimpleNamespace(draft_snapshot=draft), active))
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_audit", AsyncMock())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 根据 endpoint == 'text' 选择对应业务分支。
        if endpoint == "text":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await client.post(
                "/api/v1/content-safety/previews/text", json={"content": value, "policy_version": version}
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await client.post(
            "/api/v1/content-safety/previews/files",
            data={"policy_version": version},
            files={"file": ("sample.txt", value.encode(), "text/plain")},
        )


# 业务意图：两种预览均取消旧十万截断，按所选策略完整返回或明确 413。
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["draft", "active"])
@pytest.mark.parametrize("size", [100_010, 1_000_000])
async def test_previews_keep_full_content_or_reject(
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    version: str,
    size: int,
) -> None:
    """两种预览均取消旧十万截断，按所选策略完整返回或明确 413。"""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = "a" * size + "TAIL_MARKER"
    # 调用 preview_request 获取 response，供后续业务分支继续处理。
    response = await preview_request(monkeypatch, endpoint, version, value, 1_000_000)
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["content_hash"] == hashlib.sha256(serialized(value).encode()).hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["coverage"]["content_size"]["input_chars"] == len(serialized(value))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert api._audit.call_args.args[4]["content_hash"] == data["content_hash"]
    # 根据 size < 1000000 选择对应业务分支。
    if size < 1_000_000:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200 and data["masked_content"] == value
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 413 and data["masked_content"] is None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "压缩" in response.json()["message"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert data["coverage"]["reason"] == "content_too_large"


# 业务意图：合法百万字符以内的 UTF-8 文本不再被旧 2 MiB 上传限制提前拒绝。
async def test_preview_file_accepts_multibyte_content_beyond_old_byte_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """合法百万字符以内的 UTF-8 文本不再被旧 2 MiB 上传限制提前拒绝。"""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = "中" * 800_000
    # 调用 preview_request 获取 response，供后续业务分支继续处理。
    response = await preview_request(monkeypatch, "files", "draft", value, 1_000_000)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200 and response.json()["data"]["masked_content"] == value


# 业务意图：上传字节超限有明确 413，不执行预览或静默截取文件。
async def test_file_upload_over_byte_limit_returns_compression_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    """上传字节超限有明确 413，不执行预览或静默截取文件。"""
    # 调用 preview_request 获取 response，供后续业务分支继续处理。
    response = await preview_request(monkeypatch, "files", "draft", "a" * (4 * 1024 * 1024 + 1), 1_000_000)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 413
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["error_code"] == "CONTENT_PREVIEW_FILE_TOO_LARGE"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    api._audit.assert_not_awaited()


# 业务意图：实际 SQLite 封存及事件 API 保留拒绝、完整哈希和长度，不公开正文。
async def test_rejected_event_is_sealed_and_public_size_is_safe(event_db: AsyncSession) -> None:
    """实际 SQLite 封存及事件 API 保留拒绝、完整哈希和长度，不公开正文。"""
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = "PRIVATE_SYNTHETIC_TAIL" * 10
    # 调用 evaluate 获取 result，供后续业务分支继续处理。
    result = await evaluate(value, max_content_chars=32)
    # 调用 _write_content_event 完成当前阶段的外部交互或状态处理。
    await collect_content_event(
        event_db, safety._write_content_event,
        result=result,
        enterprise_id=7,
        user_id=9,
        access_key_id=11,
        request_id="req-size",
        protocol="openai_chat",
        model="synthetic",
        stage="input",
    )
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})
    # 准备 (item,)，作为当前流程的中间状态或输出数据。
    (item,) = response.json()["data"]["items"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["action"] == "block" and item["decision"] == "rejected"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["event_type"] == "content_validation_skipped" and item["coverage"]["status"] == "skipped"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["integrity"]["status"] == "record_valid"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["content_hash"] == result.content_hash
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["coverage"]["content_size"]["input_chars"] == len(serialized(value))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "PRIVATE_SYNTHETIC_TAIL" not in response.text


# 业务意图：真实三协议入口与生产准入均返回 413，并投影为 content 阶段拒绝。
@pytest.mark.parametrize(
    "protocol,path",
    [
        ("openai_chat", "/v1/chat/completions"),
        ("openai_responses", "/v1/responses"),
        ("anthropic_messages", "/v1/messages"),
    ],
)
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("language", ["zh-CN", "en"])
async def test_proxy_rejects_before_upstream_and_records_audit(
    monkeypatch: pytest.MonkeyPatch,
    audit_db: Any,
    protocol: str,
    path: str,
    stream: bool,
    language: str,
) -> None:
    """真实三协议入口与生产准入均返回 413，并投影为 content 阶段拒绝。"""
    # 调用 common 获取 (_, _, _, services)，供后续业务分支继续处理。
    _, _, _, services = common()
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session()
    # 准备 session.added，作为当前流程的中间状态或输出数据。
    session.added = []
    # 准备 session.add，作为当前流程的中间状态或输出数据。
    session.add = session.added.append
    # 调用 AsyncMock 获取 session.flush，供后续业务分支继续处理。
    session.flush = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        safety,
        "_content_policy",
        AsyncMock(
            return_value=SimpleNamespace(
                **{**api._default_policy(), "enabled": True, "max_content_chars": 128},
            )
        ),
    )
    # 调用 ProductionGatewayAdmission 获取 production，供后续业务分支继续处理。
    production = admission.ProductionGatewayAdmission(Factory(session), services)

    # 业务意图：执行实际准入，超限之后的任何派发都视为测试失败。
    class Facade:
        """执行实际准入，超限之后的任何派发都视为测试失败。"""

        # 业务意图：保留非流式生产准入。
        async def handle_non_stream(self, **kwargs: Any) -> Any:
            """保留非流式生产准入。"""
            # 调用 production 完成当前阶段的外部交互或状态处理。
            await collect_content_event(session, production, **kwargs, stream=False)
            # 调用 fail 完成当前阶段的外部交互或状态处理。
            pytest.fail("Oversized input reached upstream dispatch")

        # 业务意图：流式请求也必须在起流前拒绝。
        async def open_stream(self, **kwargs: Any) -> Any:
            """流式请求也必须在起流前拒绝。"""
            # 调用 production 完成当前阶段的外部交互或状态处理。
            await collect_content_event(session, production, **kwargs, stream=True)
            # 调用 fail 完成当前阶段的外部交互或状态处理。
            pytest.fail("Oversized input started streaming")

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _: Facade())
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    app.include_router(proxy_api.router)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(LanguageMiddleware)
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    app.add_middleware(RequestAuditMiddleware)
    # 准备 value，作为当前流程的中间状态或输出数据。
    value = {
        "model": "synthetic",
        "messages": [{"role": "user", "content": "x" * 150}],
        "input": "x" * 150,
        "max_tokens": 1,
        "stream": stream,
    }
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers = {"Authorization": "Bearer synthetic", "x-api-key": "synthetic", "anthropic-version": "2023-06-01"}
    # 准备 headers['Accept-Language']，作为当前流程的中间状态或输出数据。
    headers["Accept-Language"] = language
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 调用 post 获取 response，供后续业务分支继续处理。
        response = await client.post(path, json=value, headers=headers)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 413
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["error"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["code"] == "CONTENT_INPUT_TOO_LARGE"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert ("压缩" if language == "zh-CN" else "compress") in data["message"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["details"]["current_chars"] > data["details"]["max_chars"] == 128
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    services["user_request_limiter"].acquire.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.commits == 1 and len(session.added) == 1
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await request_audit.run_request_audit_pass()
    # 调用 rows 获取 (entry,)，供后续业务分支继续处理。
    (entry,) = await rows(audit_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (entry.status, entry.stage, entry.http_status) == ("rejected", "content", 413)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.reason == data["code"] and entry.validation_request_id == session.added[0].request_id
