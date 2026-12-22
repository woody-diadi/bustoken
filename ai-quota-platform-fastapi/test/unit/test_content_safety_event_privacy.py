"""事件查询隐藏正文，同时保留数据库排障证据与租户范围。"""

# 模块说明：实现 test_content_safety_event_privacy 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_content_safety_event_privacy 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 datetime 依赖，使 test_content_safety_event_privacy 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_content_safety_event_privacy 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_safety_event_privacy 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_content_safety_event_privacy 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_safety_event_privacy 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety as safety

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 test.unit.content_safety_v2，避免在本模块复制其规则
from test.unit.content_safety_v2 import enable_deferred_output_validation as enable_deferred_output_validation

# 复用真实实现 test.unit.test_be08_content_safety_workflows，避免在本模块复制其规则
from test.unit.test_be08_content_safety_workflows import policy, rule, validate

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result, Session


# 准备 PRIVATE_CONTENT，作为当前流程的中间状态或输出数据。
PRIVATE_CONTENT = "AUDIT_PRIVATE_合同正文"
# 准备 PUBLIC_FIELDS，作为当前流程的中间状态或输出数据。
PUBLIC_FIELDS = {
    "integrity",
    "coverage",
    "matched_rules",
    "primary_rule_source",
    "sources",
    "id",
    "enterprise_id",
    "user_id",
    "access_key_id",
    "request_id",
    "protocol_type",
    "request_model",
    "stage",
    "tier",
    "event_type",
    "rule_id",
    "provider",
    "decision",
    "action",
    "severity",
    "content_hash",
    "matched_paths",
    "llm_sensitive",
    "latency_ms",
    "error_code",
    "created_at",
}
# 准备 MATCH_REFERENCES，作为当前流程的中间状态或输出数据。
MATCH_REFERENCES = [
    "mask:1",
    "regex:2",
    "cel:3",
    "provider:4",
    "provider:local:5",
    "provider:error",
    "regex:6:error",
    "cel:7:error",
]


# 业务意图：只在内存 SQLite 中创建事件表，不连接业务数据库。
@pytest.fixture
async def event_db() -> AsyncIterator[AsyncSession]:
    """只在内存 SQLite 中创建事件表，不连接业务数据库。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with engine.begin() as connection:
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(ContentValidationEvent.__table__.create)
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(ContentEventChainHead.__table__.create)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield session
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：构造含历史正文与嵌套原始响应的事件，供真实查询验证。
def private_event(event_id: int, enterprise_id: int, stage: str, action: str) -> ContentValidationEvent:
    """构造含历史正文与嵌套原始响应的事件，供真实查询验证。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ContentValidationEvent(
        id=event_id,
        enterprise_id=enterprise_id,
        user_id=9,
        access_key_id=11,
        request_id=f"req-{event_id}",
        protocol_type="openai_chat",
        request_model="test-model",
        stage=stage,
        tier="local",
        event_type="content_policy_match",
        rule_id=2,
        provider="cloud-safety",
        decision="rejected" if action == "block" else "allowed",
        action=action,
        severity="high",
        content_hash="a" * 64,
        masked_excerpt=PRIVATE_CONTENT,
        matched_paths=[*MATCH_REFERENCES, PRIVATE_CONTENT, {"content": PRIVATE_CONTENT}, f"regex:2:{PRIVATE_CONTENT}"],
        llm_sensitive=True,
        llm_response_json={"nested": {"content": PRIVATE_CONTENT}},
        provider_response_json={"raw": PRIVATE_CONTENT},
        latency_ms=12,
        error_code="content_provider_unavailable",
        error_message=PRIVATE_CONTENT,
        metadata_json={"match_count": 8, "nested": [{"content": PRIVATE_CONTENT}]},
        created_at=datetime(2026, 9, 1),
    )


# 业务意图：通过实际路由和序列化查询事件，仅替换登录身份与数据库依赖。
async def query_events(db: AsyncSession, *, admin: bool, params: dict[str, Any]) -> httpx.Response:
    """通过实际路由和序列化查询事件，仅替换登录身份与数据库依赖。"""
    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)

    # 业务意图：模拟系统管理员或企业 7 的企业主。
    async def current_user() -> SimpleNamespace:
        """模拟系统管理员或企业 7 的企业主。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(enterprise_id=7, is_admin=lambda: admin)

    # 业务意图：提供已提交合成事件的内存数据库会话。
    async def database() -> AsyncIterator[AsyncSession]:
        """提供已提交合成事件的内存数据库会话。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield db

    # 准备 application.dependency_overrides[api.require_admin_or_enter…，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.require_admin_or_enterprise_owner] = current_user
    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = database
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await client.get("/api/v1/content-safety/events", params=params)


# 业务意图：新旧事件统一隐藏正文，分页筛选和企业隔离仍有效，数据库内容保持原样。
@pytest.mark.parametrize("admin", [False, True])
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("action", ["block", "log", "mask"])
async def test_events_hide_persisted_content_and_keep_query_evidence(
    event_db: AsyncSession,
    admin: bool,
    stage: str,
    action: str,
) -> None:
    """新旧事件统一隐藏正文，分页筛选和企业隔离仍有效，数据库内容保持原样。"""
    # 调用 add_all 完成当前阶段的外部交互或状态处理。
    event_db.add_all([private_event(1, 7, stage, action), private_event(2, 8, stage, action)])
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()

    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(
        event_db,
        admin=admin,
        params={
            "enterprise_id": 7,
            "stage": stage,
            "action": action,
            "rule_id": 2,
            "model": "test-model",
            "user_id": 9,
            "access_key_id": 11,
            "severity": "high",
            "page": 1,
            "per_page": 1,
        },
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["total"] == 1 and data["page"] == 1 and data["per_page"] == 1
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = data["items"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(item) == PUBLIC_FIELDS
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in json.dumps(data, ensure_ascii=False)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["id"] == 1 and item["enterprise_id"] == 7 and item["request_id"] == "req-1"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["stage"] == stage and item["action"] == action
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["tier"] == "unknown" and item["sources"] == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["decision"] == ("rejected" if action == "block" else "allowed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["matched_paths"] == MATCH_REFERENCES
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["content_hash"] == "a" * 64 and item["severity"] == "high"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["rule_id"] == 2 and item["provider"] == "cloud-safety"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["llm_sensitive"] is True and item["latency_ms"] == 12
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["error_code"] == "content_provider_unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["created_at"] == "2026-09-01T00:00:00+00:00"

    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()
    # 调用 get 获取 stored，供后续业务分支继续处理。
    stored = await event_db.get(ContentValidationEvent, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored.masked_excerpt == PRIVATE_CONTENT and stored.error_message == PRIVATE_CONTENT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored.tier == "local"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored.llm_response_json == {"nested": {"content": PRIVATE_CONTENT}}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored.provider_response_json == {"raw": PRIVATE_CONTENT}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored.metadata_json == {"match_count": 8, "nested": [{"content": PRIVATE_CONTENT}]}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT in stored.matched_paths


# 业务意图：非列表形式的历史命中证据不作为正文透传，也不影响查询成功。
@pytest.mark.parametrize("matched_paths", [None, PRIVATE_CONTENT, {"content": PRIVATE_CONTENT}])
async def test_events_do_not_expose_malformed_historical_match_paths(
    event_db: AsyncSession,
    matched_paths: Any,
) -> None:
    """非列表形式的历史命中证据不作为正文透传，也不影响查询成功。"""
    # 调用 private_event 获取 event，供后续业务分支继续处理。
    event = private_event(1, 7, "input", "block")
    # 准备 event.matched_paths，作为当前流程的中间状态或输出数据。
    event.matched_paths = matched_paths
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()

    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.json()["data"]["items"][0]["matched_paths"] == []
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in json.dumps(response.json(), ensure_ascii=False)


# 业务意图：实际评估与事件 writer 保留原有阻断/脱敏行为以及未被替换的排障摘录。
@pytest.mark.parametrize("stage", ["input", "output"])
@pytest.mark.parametrize("action", ["block", "log", "mask"])
async def test_writer_retains_excerpt_for_authorized_database_troubleshooting(stage: str, action: str) -> None:
    """实际评估与事件 writer 保留原有阻断/脱敏行为以及未被替换的排障摘录。"""
    # 调用 rule 获取 detector，供后续业务分支继续处理。
    detector = rule(3, "mask-me", action, replacement="[MASKED]", rule_type="keyword")
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(
        (Result([detector] if action == "mask" else []), Result([] if action == "mask" else [detector])),
        scalar=policy(),
    )
    # 准备 content，作为当前流程的中间状态或输出数据。
    content = f"mask-me {PRIVATE_CONTENT}"
    # 根据 action == 'block' 选择对应业务分支。
    if action == "block":
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(safety.ContentSafetyRejectedError, match="content_policy_blocked"):
            # 调用 validate 完成当前阶段的外部交互或状态处理。
            await validate(session, content, stage=stage)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 validate 获取 result，供后续业务分支继续处理。
        result = await validate(session, content, stage=stage)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert result == (content.replace("mask-me", "[MASKED]") if action == "mask" else content)

    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.action == action and event.stage == stage
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT in event.masked_excerpt
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.matched_paths == ["mask:3" if action == "mask" else "regex:3"]


# 业务意图：只映射来源枚举，恶意嵌套 metadata 和错误 tier 都不透传。
@pytest.mark.parametrize(
    "sources, tier",
    [
        (["mask"], "mask"),
        (["regex"], "regex"),
        (["cel"], "cel"),
        (["local_llm"], "local_llm"),
        (["cloud"], "cloud"),
        (["mask", "cel", "cloud"], "mixed"),
    ],
)
async def test_events_expose_only_known_source_names(event_db: AsyncSession, sources: list[str], tier: str) -> None:
    """只映射来源枚举，恶意嵌套 metadata 和错误 tier 都不透传。"""
    # 调用 private_event 获取 event，供后续业务分支继续处理。
    event = private_event(1, 7, "input", "block")
    # 准备 event.tier，作为当前流程的中间状态或输出数据。
    event.tier = "incorrect"
    # 准备 metadata，作为当前流程的中间状态或输出数据。
    metadata = {
        "source_version": 1,
        "sources": [*sources, *sources, PRIVATE_CONTENT, {"content": PRIVATE_CONTENT}],
        "raw": PRIVATE_CONTENT,
    }
    # 准备 event.metadata_json，作为当前流程的中间状态或输出数据。
    event.metadata_json = metadata
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()

    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = response.json()["data"]["items"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(item) == PUBLIC_FIELDS
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["sources"] == sources and item["tier"] == tier
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in json.dumps(response.json(), ensure_ascii=False)
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()
    # 调用 get 获取 stored，供后续业务分支继续处理。
    stored = await event_db.get(ContentValidationEvent, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored is not None and stored.metadata_json == metadata and stored.tier == "incorrect"


# 业务意图：缺少可靠来源结构的历史事件统一返回 unknown，不按旧 tier 猜测。
@pytest.mark.parametrize(
    "metadata",
    [
        None,
        [],
        {"sources": ["cloud"]},
        {"source_version": 2, "sources": ["cloud"]},
        {"source_version": 1, "sources": PRIVATE_CONTENT},
        {"source_version": 1, "sources": [PRIVATE_CONTENT, {"raw": PRIVATE_CONTENT}]},
    ],
)
async def test_missing_or_invalid_source_metadata_is_unknown(event_db: AsyncSession, metadata: Any) -> None:
    """缺少可靠来源结构的历史事件统一返回 unknown，不按旧 tier 猜测。"""
    # 调用 private_event 获取 event，供后续业务分支继续处理。
    event = private_event(1, 7, "input", "block")
    # 准备 event.metadata_json，作为当前流程的中间状态或输出数据。
    event.metadata_json = metadata
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(event)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()

    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = response.json()["data"]["items"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["sources"] == [] and item["tier"] == "unknown"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in json.dumps(response.json(), ensure_ascii=False)


# 业务意图：实际 evaluator/writer 生成的来源经数据库持久化后仍可安全查询。
async def test_recorded_sources_survive_event_persistence(event_db: AsyncSession) -> None:
    """实际 evaluator/writer 生成的来源经数据库持久化后仍可安全查询。"""
    # 调用 Session 获取 writer，供后续业务分支继续处理。
    writer = Session(
        (
            Result([rule(1, "pin", "mask")]),
            Result(),
            Result([SimpleNamespace(id=2, expression="true", action="log", severity="high")]),
        ),
        scalar=policy(cel_enabled=True),
    )
    # 调用 validate 完成当前阶段的外部交互或状态处理。
    await validate(writer, f"pin {PRIVATE_CONTENT}")
    # 调用 add 完成当前阶段的外部交互或状态处理。
    event_db.add(writer.added[0])
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await event_db.commit()
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    event_db.expunge_all()

    # 调用 query_events 获取 response，供后续业务分支继续处理。
    response = await query_events(event_db, admin=False, params={})

    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 200
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = response.json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["total"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["items"][0]["sources"] == ["mask", "cel"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["items"][0]["tier"] == "mixed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert PRIVATE_CONTENT not in json.dumps(data, ensure_ascii=False)
    # 调用 get 获取 stored，供后续业务分支继续处理。
    stored = await event_db.get(ContentValidationEvent, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored is not None and PRIVATE_CONTENT in stored.masked_excerpt
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored.tier == "mixed" and stored.metadata_json["sources"] == ["mask", "cel"]
