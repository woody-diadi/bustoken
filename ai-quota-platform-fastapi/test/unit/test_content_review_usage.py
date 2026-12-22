"""BUG-11: real adapter, durable meter, API isolation and accounting separation."""

# 模块说明：实现 test_content_review_usage 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 test_content_review_usage 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 test_content_review_usage 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_content_review_usage 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_content_review_usage 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_content_review_usage 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_safety_api as api

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import review_usage as usage

# 复用真实实现 app.domains.integrations.review_usage_models，避免在本模块复制其规则
from app.domains.integrations.review_usage_models import ContentReviewCall as Call

# 复用真实实现 test.unit.test_content_safety_local_preview，避免在本模块复制其规则
from test.unit.test_content_safety_local_preview import preview, snapshot

# 复用真实实现 test.unit.test_content_safety_provider_evidence，避免在本模块复制其规则
from test.unit.test_content_safety_provider_evidence import local_adapter, run_validation, writer


# 业务意图：File-backed SQLite permits independent committed meter and rolled-back callers.
@pytest.fixture
async def meter(monkeypatch, tmp_path):
    """File-backed SQLite permits independent committed meter and rolled-back callers."""
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'meter.sqlite'}")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with engine.begin() as conn:
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await conn.run_sync(Call.__table__.create)
    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(usage, "async_session", factory)
    # 执行当前表达式，保持其副作用和初始化时序。
    yield factory
    # 调用 dispose 完成当前阶段的外部交互或状态处理。
    await engine.dispose()


# 业务意图：Read durable rows in a fresh transaction.
async def calls(meter):
    """Read durable rows in a fresh transaction."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with meter() as db:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await db.scalars(select(Call).order_by(Call.created_at, Call.id))).all())


# 业务意图：Blocking and rollback cannot erase consumption or create customer ledger rows.
@pytest.mark.parametrize("decision", ["allow", "block"])
@pytest.mark.parametrize(
    "tokens,quality,expected",
    [
        ({"prompt_eval_count": 120, "eval_count": 15}, "known", (120, 15)),
        ({"prompt_eval_count": 0, "eval_count": 0}, "known", (0, 0)),
        ({}, "unknown", (None, None)),
        ({"prompt_eval_count": 4}, "partial", (4, None)),
        ({"prompt_eval_count": -1, "eval_count": True}, "invalid", (None, None)),
        ({"prompt_eval_count": "10", "eval_count": 2**63}, "invalid", (None, None)),
    ],
)
async def test_actual_runtime_records_usage_and_event_link(monkeypatch, meter, decision, tokens, quality, expected):
    """Blocking and rollback cannot erase consumption or create customer ledger rows."""
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": json.dumps({"decision": decision}), **tokens}, metering=True)
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=False, local=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 调用 rollback 完成当前阶段的外部交互或状态处理。
    await session.rollback()
    # 调用 calls 获取 rows，供后续业务分支继续处理。
    rows = await calls(meter)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(rows) == 1
    # 准备 row，作为当前流程的中间状态或输出数据。
    row = rows[0]
    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.request_id == event.request_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.purpose, row.status, row.decision) == ("runtime", "success", decision)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.input_tokens, row.output_tokens) == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.usage_quality == quality
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.provider_account_id, row.provider_model_id, row.binding_id) == (5, 4, 19)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.policy_version == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.id == event.llm_response_json["attempts"][0]["review_call_id"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 1  # Content event only; no billing, quota or usage ledger writes.


# 业务意图：HTTP and decision errors do not erase usage already reported by the provider.
@pytest.mark.parametrize(
    "failure,status,body,quality",
    [
        (TimeoutError(), 200, {}, "unknown"),
        (None, 503, {"prompt_eval_count": 2}, "partial"),
        (None, 200, "invalid-json", "unknown"),
        (None, 200, {"response": "invalid-decision", "eval_count": 4}, "partial"),
    ],
)
async def test_failed_calls_retain_known_or_unknown_consumption(monkeypatch, meter, failure, status, body, quality):
    """HTTP and decision errors do not erase usage already reported by the provider."""
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, body, status=status, failure=failure, metering=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(writer(cloud=False, local=True))
    # 调用 calls 获取 (row,)，供后续业务分支继续处理。
    (row,) = await calls(meter)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.status == "error"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.error_type and row.finished_at
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.usage_quality == quality


# 业务意图：Capture OpenAI-compatible counters before output truncation as well as Ollama counters.
async def test_openai_compatible_usage(monkeypatch, meter):
    """Capture OpenAI-compatible counters before output truncation as well as Ollama counters."""
    # 调用 local_adapter 获取 adapter，供后续业务分支继续处理。
    adapter = local_adapter(
        monkeypatch,
        {
            "choices": [{"message": {"content": '{"decision":"allow"}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 15},
        },
        metering=True,
    )
    # 准备 adapter.provider_type，作为当前流程的中间状态或输出数据。
    adapter.provider_type = "vllm_openai"
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(writer(cloud=False, local=True))
    # 调用 calls 获取 (row,)，供后续业务分支继续处理。
    (row,) = await calls(meter)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.status, row.input_tokens, row.output_tokens, row.usage_quality) == ("success", 120, 15, "known")


async def test_same_review_context_replays_decision_without_second_upstream(monkeypatch, meter):
    """A completed review remains one consumed call, while changed input conflicts."""
    # 为 same_review_context_replays_decision_without_second_upstream 准备 adapter 场景数据
    adapter = local_adapter(monkeypatch, {"response": '{"decision":"block"}', "eval_count": 3}, metering=True)
    # 等待 run_validation 完成 test_same_review_context_replays_decision_without_second_upstream 此阶段的边界操作
    await run_validation(writer(cloud=False, local=True))
    # 为 same_review_context_replays_decision_without_second_upstream 准备 replay 场景数据
    replay = writer(cloud=False, local=True)
    # 等待 run_validation 完成 test_same_review_context_replays_decision_without_second_upstream 此阶段的边界操作
    await run_validation(replay)
    # 核对 adapter.client.request.call_count 满足 same_review_context_replays_decision_without_second_upstream 的预期契约
    assert adapter.client.request.call_count == 1
    # 核对 len、calls、meter 满足 same_review_context_replays_decision_without_second_upstream 的预期契约
    assert len(await calls(meter)) == 1
    # 核对 replay.added[索引].llm_response_json、replay.added 满足 same_review_context_replays_decision_without_second_upstrea…
    assert replay.added[0].llm_response_json["attempts"][0]["replayed"] is True
    # 为 same_review_context_replays_decision_without_second_upstream 准备 conflict 场景数据
    conflict = writer(cloud=False, local=True)
    # 等待 run_validation 完成 test_same_review_context_replays_decision_without_second_upstream 此阶段的边界操作
    await run_validation(conflict, content="different input")
    # 核对 adapter.client.request.call_count 满足 same_review_context_replays_decision_without_second_upstream 的预期契约
    assert adapter.client.request.call_count == 1
    # 核对 conflict.added[索引].error_code、conflict.added 满足 same_review_context_replays_decision_without_second_upstream 的…
    assert conflict.added[0].error_code == "content_provider_unavailable"


# 业务意图：Do not invoke without a durable start; a failed final write leaves an explicit unfinished call.
@pytest.mark.parametrize("operation", ["begin_call", "finish_call"])
async def test_storage_failure_is_visible_and_never_invents_usage(monkeypatch, meter, operation):
    """Do not invoke without a durable start; a failed final write leaves an explicit unfinished call."""
    # 调用 local_adapter 获取 adapter，供后续业务分支继续处理。
    adapter = local_adapter(monkeypatch, {"response": '{"decision":"allow"}'}, metering=True)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(usage, operation, AsyncMock(side_effect=ConnectionError()))
    # 调用 writer 获取 session，供后续业务分支继续处理。
    session = writer(cloud=False, local=True)
    # 调用 run_validation 完成当前阶段的外部交互或状态处理。
    await run_validation(session)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert session.added[0].error_code == "content_provider_unavailable"
    # 调用 calls 获取 rows，供后续业务分支继续处理。
    rows = await calls(meter)
    # 根据 operation == 'begin_call' 选择对应业务分支。
    if operation == "begin_call":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert rows == [] and adapter.client.request.call_count == 0
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert len(rows) == 1 and rows[0].status == "started" and rows[0].input_tokens is None


# 业务意图：Both ASGI preview routes use real metering and their selected snapshot.
@pytest.mark.parametrize("endpoint", ["text", "files"])
@pytest.mark.parametrize("version", ["active", "draft"])
async def test_actual_previews_have_distinct_non_business_identifiers(monkeypatch, meter, endpoint, version):
    """Both ASGI preview routes use real metering and their selected snapshot."""
    # 调用 local_adapter 完成当前阶段的外部交互或状态处理。
    local_adapter(monkeypatch, {"response": '{"decision":"block"}', "eval_count": 15}, metering=True)
    # 调用 preview 获取 result，供后续业务分支继续处理。
    result = await preview(monkeypatch, endpoint, version, snapshot("active"), snapshot("draft"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200
    # 调用 calls 获取 (row,)，供后续业务分支继续处理。
    (row,) = await calls(meter)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.purpose == "preview" and row.request_id is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.context_id == result.json()["data"]["preview_id"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.policy_source == version
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.provider_model_id == 4
    # 核对 row.collection_id、version 满足 actual_previews_have_distinct_non_business_identifiers 的预期契约
    assert row.collection_id == (102 if version == "active" else 202)


# 业务意图：Construct a legitimate independently identified invocation.
def call_values(enterprise=7, purpose="runtime", context_id="context"):
    """Construct a legitimate independently identified invocation."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return usage.new_call(
        policy=SimpleNamespace(local_account_pool_id=3, local_collection_id=4),
        enterprise_id=enterprise,
        stage="input",
        identity={"provider_account_id": 5, "binding_id": 19, "model": "review-model",
                  "provider_model_id": 4, "provider_id": 6, "collection_id": 4, "endpoint_identity": "a" * 64},
        context=usage.ReviewContext(purpose, context_id, request_id="req-1" if purpose == "runtime" else None),
    )


# 业务意图：Exactly one terminal transition; crashes retain a started/unknown record.
async def test_duplicate_delivery_and_interruption(meter):
    """Exactly one terminal transition; crashes retain a started/unknown record."""
    # 调用 call_values 获取 values，供后续业务分支继续处理。
    values = call_values()
    # 调用 begin_call 完成当前阶段的外部交互或状态处理。
    await usage.begin_call(values)
    # 调用 begin_call 完成当前阶段的外部交互或状态处理。
    with pytest.raises(ValueError, match="content_review_call_unresolved"):
        # 等待 usage.begin_call 完成 test_duplicate_delivery_and_interruption 此阶段的边界操作
        await usage.begin_call(values)
    # 调用 finish_call 完成当前阶段的外部交互或状态处理。
    await usage.finish_call(values["id"], response={}, decision=None, failure=asyncio.CancelledError())
    # 调用 finish_call 完成当前阶段的外部交互或状态处理。
    await usage.finish_call(values["id"], response={"usage": {"input_tokens": 999}}, decision="allow", failure=None)
    # 调用 begin_call 完成当前阶段的外部交互或状态处理。
    with pytest.raises(ValueError, match="content_review_call_unresolved"):
        # 等待 usage.begin_call 完成 test_duplicate_delivery_and_interruption 此阶段的边界操作
        await usage.begin_call(call_values())
    # 等待 usage.begin_call 完成 test_duplicate_delivery_and_interruption 此阶段的边界操作
    await usage.begin_call(call_values(context_id="independent"))
    # 调用 calls 获取 rows，供后续业务分支继续处理。
    rows = await calls(meter)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(rows) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows[0].status == "interrupted" and rows[0].input_tokens is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rows[1].status == "started" and rows[1].usage_quality == "unknown"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="content_review_request_conflict"):
        # 调用 begin_call 完成当前阶段的外部交互或状态处理。
        await usage.begin_call({**values, "enterprise_id": 8})


# 业务意图：Exercise the actual authorized query route.
async def query(meter, params, admin=False):
    """Exercise the actual authorized query route."""
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    app.include_router(api.router)

    # 验证 db 场景，覆盖预期结果与失败语义。
    async def db():
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with meter() as session:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield session

    # 准备 app.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[api.get_db] = db
    # 准备 app.dependency_overrides[api.require_admin_or_enterprise_ow…，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[api.require_admin_or_enterprise_owner] = lambda: SimpleNamespace(
        enterprise_id=7, is_admin=lambda: admin
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await client.get("/api/v1/content-safety/review-usage", params=params)


# 业务意图：Known sums, incomplete counters and filters preserve enterprise separation.
async def test_queries_aggregate_only_authorized_filtered_calls(meter):
    """Known sums, incomplete counters and filters preserve enterprise separation."""
    # 遍历 [(7, 'runtime'), (7, 'preview'), (8, 'runtime')]，逐项执行当前集合的处理逻辑。
    for enterprise, purpose in [(7, "runtime"), (7, "preview"), (8, "runtime")]:
        # 调用 call_values 获取 values，供后续业务分支继续处理。
        values = call_values(enterprise, purpose)
        # 调用 begin_call 完成当前阶段的外部交互或状态处理。
        await usage.begin_call(values)
        # 调用 finish_call 完成当前阶段的外部交互或状态处理。
        await usage.finish_call(
            values["id"], response={"usage": {"input_tokens": 120, "output_tokens": 15}}, decision="block", failure=None
        )
    # 调用 begin_call 完成当前阶段的外部交互或状态处理。
    await usage.begin_call(call_values(context_id="unfinished"))
    # 准备 response，作为当前流程的中间状态或输出数据。
    assert (await query(meter, {"enterprise_id": 8})).status_code == 403
    # 保留 response 的实际执行结果，供 queries_aggregate_only_authorized_filtered_calls 核对行为
    response = (await query(meter, {"enterprise_id": 7})).json()["data"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response["total"] == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response["summary"]["known_input_tokens"] == 240
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response["summary"]["incomplete_usage_calls"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response["summary"]["unfinished_calls"] == 1
    # 遍历 [({'purpose': 'preview'}, 1), ({'provider_account_id': 6}, 0), ({'provi…，逐项执行当前集合的处理逻辑。
    for filters, total in [
        ({"purpose": "preview"}, 1),
        ({"provider_account_id": 6}, 0),
        ({"provider_model_id": 4}, 3),
        ({"request_id": "req-1"}, 2),
        ({"start_at": "2100-01-01T08:00:00+08:00"}, 0),
    ]:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await query(meter, filters)).json()["data"]["total"] == total
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await query(meter, {"enterprise_id": 8}, admin=True)).json()["data"]["total"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await query(meter, {}, admin=True)).json()["code"] != 200
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with meter() as db:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await db.scalar(select(func.count()).select_from(Call)) == 4
