"""BUG-12: real ASGI arrivals, durable delivery, final stream outcomes and isolation."""

# 模块说明：实现 test_request_audit 的职责、边界和可观察行为。

# 固定事件时间，验证后续更新不会改写已经交付的快照。
from datetime import datetime

# 装配 json 依赖，使 test_request_audit 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_request_audit 使用标准接口完成其职责
from types import SimpleNamespace

# 同时观察异步数据库交付与同步磁盘兜底，保证非法字段没有写入副作用。
from unittest.mock import AsyncMock, Mock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_request_audit 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.background.results，避免在本模块复制其规则
from app.background.results import collect_pass_counts

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_admission as admission

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import proxy_api

# 复用真实实现 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit_api as api

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry as Entry

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Event

# 复用真实实现 app.domains.integrations.review_usage_models，避免在本模块复制其规则
from app.domains.integrations.review_usage_models import ContentReviewCall

# 复用真实实现 test.unit.test_be08_gateway_admission_acceptance，避免在本模块复制其规则
from test.unit.test_be08_gateway_admission_acceptance import Factory, Result, Session, common

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event


# 业务意图：Real isolated tables; independent sessions must commit before any projection exists.
@pytest.fixture
async def audit_db(monkeypatch, tmp_path):
    """Real isolated tables; independent sessions must commit before any projection exists."""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'audit.sqlite'}")
    # 调用 listen 完成当前阶段的外部交互或状态处理。
    event.listen(engine.sync_engine, "connect", lambda conn, _: conn.create_function("CHAR_LENGTH", 1, len))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with engine.begin() as db:
        # 遍历 (Entry, Event, ContentValidationEvent, ContentReviewCall, GatewayReques…，逐项执行当前集合的处理逻辑。
        for model in (
            Entry,
            Event,
            ContentValidationEvent,
            ContentReviewCall,
            GatewayRequest,
            ProviderAttempt,
            UsageRecord,
        ):
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await db.run_sync(model.__table__.create)
    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit, "async_session", factory)
    # 在线写池同样指向隔离夹具，所有审计测试均不得意外连接部署数据库。
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 执行当前表达式，保持其副作用和初始化时序。
    yield factory
    # 调用 dispose 完成当前阶段的外部交互或状态处理。
    await engine.dispose()


# 业务意图：Read committed facts in a fresh session.
async def rows(factory, model=Entry):
    """Read committed facts in a fresh session."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as db:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return list((await db.scalars(select(model))).all())


# 业务意图：Call the real proxy route through the audit middleware.
async def post(*, headers=None, content=None, application=None):
    """Call the real proxy route through the audit middleware."""
    # 准备 app，作为当前流程的中间状态或输出数据。
    app = application or FastAPI()
    # 根据 application is None 选择对应业务分支。
    if application is None:
        # 调用 include_router 完成当前阶段的外部交互或状态处理。
        app.include_router(proxy_api.router)
        # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
        app.add_middleware(RequestAuditMiddleware)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await client.post("/v1/chat/completions", headers=headers, content=content)


# 混合合法和非法字段也必须整体拒绝，不得先修改状态或消耗事件序号。
@pytest.mark.parametrize("forbidden", ["id", "sequence", "created_at", "unknown_field"])
async def test_emit_rejects_metadata_before_any_side_effect(monkeypatch: pytest.MonkeyPatch, forbidden: str) -> None:
    # 使用独立上下文并拦截两种交付通道，避免触达实际数据库或磁盘。
    initial = {"id": "entry-7", "sequence": 3, "enterprise_id": 7, "stage": "credentials"}
    # 为 emit_rejects_metadata_before_any_side_effect 准备 context 场景数据
    context = audit.AuditContext(dict(initial))
    # 为 emit_rejects_metadata_before_any_side_effect 准备 (persist, spool) 场景数据
    persist, spool = AsyncMock(), Mock()
    # 为 emit_rejects_metadata_before_any_side_effect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", persist)
    # 为 emit_rejects_metadata_before_any_side_effect 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "spool", spool)
    # 为 emit_rejects_metadata_before_any_side_effect 准备 token 场景数据
    token = audit.current.set(context)
    # 无论校验结果如何都归还上下文，防止影响后续用例。
    try:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 emit_rejects_metadata_before_any_side_effect 通过
        with pytest.raises(ValueError, match=r"^unsupported request audit metadata$"):
            # 等待 audit.emit 完成 test_emit_rejects_metadata_before_any_side_effect 此阶段的边界操作
            await audit.emit(**{"stage": "body", forbidden: "invalid"})
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 audit.current.reset 完成 test_emit_rejects_metadata_before_any_side_effect 此阶段的边界操作
        audit.current.reset(token)
    # 拒绝必须发生在锁内状态更新和两种持久化路径之前。
    assert context.snapshot == initial
    # 核对 context.recording_failed 满足 emit_rejects_metadata_before_any_side_effect 的预期契约
    assert not context.recording_failed
    # 核对 emit_rejects_metadata_before_any_side_effect 的调用或失败契约，防止仅返回成功而漏验副作用
    persist.assert_not_awaited()
    # 核对 emit_rejects_metadata_before_any_side_effect 的调用或失败契约，防止仅返回成功而漏验副作用
    spool.assert_not_called()


# 共用字段白名单后，各租户上下文和每次交付的快照仍需独立。
async def test_emit_keeps_snapshots_and_request_contexts_independent(monkeypatch: pytest.MonkeyPatch) -> None:
    # 固定时间并保留交付参数的原始引用，以发现错误复用可变快照的问题。
    now = datetime(2026, 9, 29, 12, 0)
    # 为 emit_keeps_snapshots_and_request_contexts_independent 准备 persist 场景数据
    persist = AsyncMock()
    # 为 emit_keeps_snapshots_and_request_contexts_independent 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "utc_naive_now", lambda: now)
    # 为 emit_keeps_snapshots_and_request_contexts_independent 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", persist)
    # 为 emit_keeps_snapshots_and_request_contexts_independent 准备 expected 场景数据
    expected = []
    # 两个请求各发两次事件，覆盖白名单复用和请求切换后的序号隔离。
    for enterprise_id in (7, 8):
        # 为 emit_keeps_snapshots_and_request_contexts_independent 准备 initial 场景数据
        initial = {"id": f"entry-{enterprise_id}", "sequence": 0, "enterprise_id": enterprise_id}
        # 为 emit_keeps_snapshots_and_request_contexts_independent 准备 context 场景数据
        context = audit.AuditContext(dict(initial))
        # 为 emit_keeps_snapshots_and_request_contexts_independent 准备 token 场景数据
        token = audit.current.set(context)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 逐轮处理 enumerate，使 test_emit_keeps_snapshots_and_request_contexts_independent 按声明的范围推进
            for sequence, stage in enumerate(("credentials", "body"), start=1):
                # 等待 audit.emit 完成 test_emit_keeps_snapshots_and_request_contexts_independent 此阶段的边界操作
                await audit.emit(stage=stage)
                # 通过 expected.append 维护 test_emit_keeps_snapshots_and_request_contexts_independent 的阶段集合，使后续成员处理基于最新状态
                expected.append({**initial, "sequence": sequence, "stage": stage, "updated_at": now.isoformat()})
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 audit.current.reset 完成 test_emit_keeps_snapshots_and_request_contexts_independent 此阶段的边界操作
            audit.current.reset(token)
        # 上下文保留最新状态，但不能回写之前交付的快照。
        assert context.snapshot == expected[-1]
    # 比较所有完整快照，而非仅检查调用次数或最新序号。
    delivered = [call.args[0] for call in persist.await_args_list]
    # 核对 expected、key、value、item、delivered 满足 emit_keeps_snapshots_and_request_contexts_independent 的预期契约
    assert [{key: value for key, value in item.items() if key != "_delivery"} for item in delivered] == expected
    # 核对 item、delivered、expected 满足 emit_keeps_snapshots_and_request_contexts_independent 的预期契约
    assert [item["_delivery"]["event_id"] for item in delivered] == [
        f"{item['id']}:{item['sequence']}" for item in expected
    ]


# 没有请求上下文的调用沿用直接返回语义，即使包含未知字段也不写入。
async def test_emit_without_context_remains_a_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    # 显式清空当前上下文，隔离用例运行环境。
    persist = AsyncMock()
    # 为 emit_without_context_remains_a_noop 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", persist)
    # 为 emit_without_context_remains_a_noop 准备 token 场景数据
    token = audit.current.set(None)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 audit.emit 完成 test_emit_without_context_remains_a_noop 此阶段的边界操作
        await audit.emit(unknown_field="ignored")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 audit.current.reset 完成 test_emit_without_context_remains_a_noop 此阶段的边界操作
        audit.current.reset(token)
    # 不得因为白名单初始化或校验顺序变化而创建事件。
    persist.assert_not_awaited()


# 业务意图：Recognize empty passes while retaining database and fallback recovery work counts.
@pytest.mark.parametrize("delivery", ["empty", "database", "spool"])
async def test_pass_reports_idle_and_completed_work_for_log_sampling(
    audit_db: async_sessionmaker, monkeypatch: pytest.MonkeyPatch, delivery: str
) -> None:
    """Recognize empty passes while retaining database and fallback recovery work counts."""
    # 根据 delivery == 'database' 选择对应业务分支。
    if delivery == "database":
        # 调用 post 完成当前阶段的外部交互或状态处理。
        await post(content=b"{}")
    # 根据 delivery == 'spool' 选择对应业务分支。
    elif delivery == "spool":
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with monkeypatch.context() as patch:
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            patch.setattr(audit, "persist", AsyncMock(side_effect=ConnectionError()))
            # 调用 post 完成当前阶段的外部交互或状态处理。
            await post(content=b"{}")

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 调用 run_request_audit_pass 获取 result，供后续业务分支继续处理。
        result = await audit.run_request_audit_pass()
        # 调用 adopt_returned_counts 完成当前阶段的外部交互或状态处理。
        counts.adopt_returned_counts(result)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(result) == {"recovered", "projected"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.reported
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.empty == (delivery == "empty")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.outcome == ("idle" if delivery == "empty" else "succeeded")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.details == result
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.processed == result["recovered"] + result["projected"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (result["recovered"] > 0) == (delivery == "spool")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (result["projected"] > 0) == (delivery != "empty")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(await rows(audit_db)) == int(delivery != "empty")

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as next_counts:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await audit.run_request_audit_pass() == {"recovered": 0, "projected": 0}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert next_counts.empty and next_counts.outcome == "idle"


# 业务意图：Untrusted trace/tenant headers cannot define audit identity or tenant ownership.
@pytest.mark.parametrize(
    # Authentication and malformed-body failures have different stable HTTP contracts.
    "headers,content,code,stage,status_code",
    [
        ({}, b"{}", "missing_access_key", "credentials", 401),
        ({"Authorization": "Bearer SECRET_CREDENTIAL"}, b"PRIVATE_invalid_json", "invalid_json", "body", 400),
        ({"Authorization": "Bearer SECRET_CREDENTIAL"}, b"[]", "invalid_request_body", "body", 400),
    ],
)
async def test_early_rejections_are_durable_without_gateway_or_secrets(
    audit_db, headers, content, code, stage, status_code
):
    """Untrusted trace/tenant headers cannot define audit identity or tenant ownership."""
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = await post(headers={**headers, "X-Trace-ID": "forged", "X-Enterprise-ID": "7"}, content=content)
    # Either generic client error is insufficient: the recorded stage must match the precise rejection.
    assert response.status_code == status_code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await rows(audit_db) == []  # Projection is intentionally asynchronous.
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 调用 rows 获取 (row,)，供后续业务分支继续处理。
    (row,) = await rows(audit_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.id == response.headers["x-request-audit-id"] and row.id != "forged"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.reason, row.stage, row.status, row.enterprise_id) == (code, stage, "rejected", None)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.request_id is None and row.finished_at is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await rows(audit_db, GatewayRequest) == []
    # 调用 dumps 获取 serialized，供后续业务分支继续处理。
    serialized = json.dumps([item.snapshot for item in await rows(audit_db, Event)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "SECRET_CREDENTIAL" not in serialized and "PRIVATE_invalid_json" not in serialized


# 业务意图：Use the actual production admission, replacing only external authorization/routing boundaries.
@pytest.mark.parametrize(
    "failure,stage,enterprise",
    [
        ("invalid_key", "authentication", None),
        ("ip_not_allowed", "ip_policy", 7),
        ("content_policy_blocked", "content", 7),
        ("user_rate_exceeded", "user_limits", 7),
        ("collection_mapping_missing", "routing", 7),
    ],
)
async def test_real_production_admission_marks_verified_identity_and_stop_stage(
    monkeypatch, audit_db, failure, stage, enterprise
):
    """Use the actual production admission, replacing only external authorization/routing boundaries."""
    # 调用 common 获取 (_, _, _, services)，供后续业务分支继续处理。
    _, _, _, services = common()
    # 根据 failure == 'invalid_key' 选择对应业务分支。
    if failure == "invalid_key":
        # 调用 GatewayError 获取 services['access_keys'].authenticate.side_effect，供后续业务分支继续处理。
        services["access_keys"].authenticate.side_effect = GatewayError(failure, status_code=401)
    # 根据 failure == 'user_rate_exceeded' 选择对应业务分支。
    if failure == "user_rate_exceeded":
        # 调用 GatewayError 获取 services['user_request_limiter'].acquire.side_effect，供后续业务分支继续处理。
        services["user_request_limiter"].acquire.side_effect = GatewayError(failure, status_code=429)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": failure != "ip_not_allowed"})
    )
    # 调用 AsyncMock 获取 validation，供后续业务分支继续处理。
    validation = AsyncMock(return_value={"model": "gpt"})
    # 根据 failure == 'content_policy_blocked' 选择对应业务分支。
    if failure == "content_policy_blocked":
        # 调用 ContentSafetyRejectedError 获取 validation.side_effect，供后续业务分支继续处理。
        validation.side_effect = admission.ContentSafetyRejectedError(failure)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission, "validate_content", validation)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        admission, "SqlAlchemyRateCatalogSource", lambda *args: SimpleNamespace(find_aliases=AsyncMock(return_value=[]))
    )
    # 调用 ProductionGatewayAdmission 获取 production，供后续业务分支继续处理。
    production = admission.ProductionGatewayAdmission(Factory(Session()), services)

    # 业务意图：Keep real proxy parsing and admission while avoiding a business ledger/database.
    class Facade:
        """Keep real proxy parsing and admission while avoiding a business ledger/database."""

        # 验证 handle non stream 场景，覆盖预期结果与失败语义。
        async def handle_non_stream(self, **kwargs):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await production(**kwargs, stream=False)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value={}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "GatewayOrchestrator", lambda _: Facade())
    # 调用 post 完成当前阶段的外部交互或状态处理。
    await post(headers={"Authorization": "Bearer SECRET"}, content=b'{"model":"gpt","messages":[]}')
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 调用 rows 获取 (row,)，供后续业务分支继续处理。
    (row,) = await rows(audit_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (row.reason, row.stage, row.enterprise_id) == (failure, stage, enterprise)
    # 根据 stage == 'content' 选择对应业务分支。
    if stage == "content":
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row.validation_request_id and row.request_id is None


# 业务意图：Observe actual completion and record only successfully sent response bytes.
@pytest.mark.parametrize(
    "outcome",
    [
        "completed",
        "upstream_error",
        "disconnect",
        "send_disconnect",
        "settlement_error",
        "unknown_usage",
        "gateway_failed",
        "gateway_pending",
        "gateway_handed_off",
        "handoff_unknown",
        "handoff_failed",
        "handoff_reset",
        "handoff_send_disconnect",
        "handoff_runtime_error",
    ],
)
async def test_actual_asgi_completion_not_header_200(audit_db, outcome):
    """Observe actual completion and record only successfully sent response bytes."""

    # 验证 downstream 场景，覆盖预期结果与失败语义。
    async def downstream(scope, receive, send):
        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await audit.emit(enterprise_id=7, request_id="req-logical", streaming=True, stage="upstream")
        # 依据 outcome 区分处理路径，保证 downstream 只执行适用分支
        if outcome in {"gateway_handed_off", "handoff_unknown", "handoff_failed", "handoff_reset", "handoff_send_disconnect", "handoff_runtime_error"}:
            # 调用 audit.mark_settlement_handoff 完成 downstream 此阶段的边界操作
            audit.mark_settlement_handoff(request_id="req-logical", attempt_no=1)
        # 依据 outcome 区分处理路径，保证 downstream 只执行适用分支
        if outcome == "handoff_reset":
            # 等待 audit.emit 完成 downstream 此阶段的边界操作
            await audit.emit(stage="upstream")
        # 调用 send 完成当前阶段的外部交互或状态处理。
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # 调用 send 完成当前阶段的外部交互或状态处理。
        await send({"type": "http.response.body", "body": b"PRIVATE_MODEL_CHUNK", "more_body": True})
        # 根据 outcome == 'upstream_error' 选择对应业务分支。
        if outcome in {"upstream_error", "handoff_runtime_error"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("PRIVATE_UPSTREAM_ERROR")
        # 根据 outcome == 'disconnect' 选择对应业务分支。
        if outcome == "disconnect":
            # 调用 receive 完成当前阶段的外部交互或状态处理。
            await receive()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await audit.emit(
            stage="settlement",
            gateway_status={
                "unknown_usage": "unknown_usage",
                "gateway_failed": "failed",
                "gateway_pending": "accounting_pending",
                "gateway_handed_off": "accounting_pending",
                "handoff_unknown": "unknown_usage",
                "handoff_failed": "failed",
                "handoff_reset": "accounting_pending",
            }.get(outcome, "accounted"),
        )
        # 根据 outcome == 'settlement_error' 选择对应业务分支。
        if outcome == "settlement_error":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("PRIVATE_SETTLEMENT_ERROR")
        # 调用 send 完成当前阶段的外部交互或状态处理。
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    # 准备 messages，作为当前流程的中间状态或输出数据。
    messages = []

    # 验证 send 场景，覆盖预期结果与失败语义。
    async def send(message):
        # 根据 outcome == 'send_disconnect' and message['type'] == 'http.response.body' 选择对应业务分支。
        if outcome in {"send_disconnect", "handoff_send_disconnect"} and message["type"] == "http.response.body":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise OSError("client gone")
        # 调用 append 完成当前阶段的外部交互或状态处理。
        messages.append(message)

    # 调用 RequestAuditMiddleware 获取 application，供后续业务分支继续处理。
    application = RequestAuditMiddleware(downstream)
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope = {"type": "http", "path": "/v1/chat/completions", "method": "POST"}
    # 根据 outcome in {'upstream_error', 'settlement_error', 'send_disconnect'} 选择对应业务分支。
    if outcome in {"upstream_error", "settlement_error", "send_disconnect", "handoff_send_disconnect", "handoff_runtime_error"}:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises((RuntimeError, OSError)):
            # 调用 application 完成当前阶段的外部交互或状态处理。
            await application(scope, AsyncMock(return_value={"type": "http.disconnect"}), send)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 application 完成当前阶段的外部交互或状态处理。
        await application(scope, AsyncMock(return_value={"type": "http.disconnect"}), send)
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 调用 rows 获取 (row,)，供后续业务分支继续处理。
    (row,) = await rows(audit_db)
    # 调用 get 获取 expected，供后续业务分支继续处理。
    expected = {
        "upstream_error": "failed",
        "settlement_error": "failed",
        "disconnect": "disconnected",
        "send_disconnect": "disconnected",
        "unknown_usage": "indeterminate",
        "gateway_failed": "failed",
        "gateway_pending": "indeterminate",
        "gateway_handed_off": "completed",
        "handoff_unknown": "indeterminate",
        "handoff_failed": "failed",
        "handoff_reset": "indeterminate",
        "handoff_send_disconnect": "disconnected",
        "handoff_runtime_error": "failed",
    }.get(outcome, outcome)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.status == expected and row.http_status == 200
    # 保证内部不变量成立，避免无效状态继续传播。
    # 即使后续断连、结算失败或用量不确定，也不能把正常模型内容留存在任何请求记录。
    snapshots = [item.snapshot for item in await rows(audit_db, Event)]
    # 核对 json.dumps、snapshots 满足 actual_asgi_completion_not_header_200 的预期契约
    assert "PRIVATE_" not in json.dumps(snapshots)
    # 核对 row.client_response、row.upstream_response 满足 actual_asgi_completion_not_header_200 的预期契约
    assert row.client_response is None and row.upstream_response is None
    # 依据 outcome 区分处理路径，保证 test_actual_asgi_completion_not_header_200 只执行适用分支
    if outcome == "gateway_handed_off":
        # 核对 row.gateway_status 满足 actual_asgi_completion_not_header_200 的预期契约
        assert row.gateway_status == "accounting_pending"
        # 核对 snapshots 满足 actual_asgi_completion_not_header_200 的预期契约
        assert snapshots[-1]["_delivery"]["settlement_handoff"] == {
            "request_id": "req-logical", "attempt_no": 1, "state": "committed"
        }
    # 依据 outcome 区分处理路径，保证 test_actual_asgi_completion_not_header_200 只执行适用分支
    if outcome in {"gateway_pending", "handoff_reset"}:
        # 核对 snapshots 满足 actual_asgi_completion_not_header_200 的预期契约
        assert "settlement_handoff" not in snapshots[-1]["_delivery"]


# 业务意图：A database outage persists disk events; replay and late events never duplicate arrivals or regress state.
async def test_fallback_recovery_redelivery_and_out_of_order_projection(monkeypatch, audit_db, tmp_path):
    """A database outage persists disk events; replay and late events never duplicate arrivals or regress state."""
    # 准备 persist，作为当前流程的中间状态或输出数据。
    persist = audit.persist
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit, "persist", AsyncMock(side_effect=ConnectionError()))
    # 调用 post 完成当前阶段的外部交互或状态处理。
    await post(content=b"{}")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert list((tmp_path / "spool").glob("*.json"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit, "persist", persist)
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 调用 rows 获取 saved，供后续业务分支继续处理。
    saved = await rows(audit_db, Event)
    # 遍历 reversed(saved)，逐项执行当前集合的处理逻辑。
    for item in reversed(saved):
        # 调用 persist 完成当前阶段的外部交互或状态处理。
        await audit.persist(item.snapshot)
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 调用 rows 获取 (entry,)，供后续业务分支继续处理。
    (entry,) = await rows(audit_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert entry.status == "rejected"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(await rows(audit_db, Event)) == len(saved)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not list((tmp_path / "spool").glob("*.json"))
    # 准备 newer，作为当前流程的中间状态或输出数据。
    newer = {**saved[-1].snapshot, "id": "b" * 32, "sequence": 20}
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await audit.persist(newer)
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 调用 persist 完成当前阶段的外部交互或状态处理。
    await audit.persist({**newer, "sequence": 1, "status": "started"})
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row.status == "rejected" for row in await rows(audit_db))


# 业务意图：Exercise real admission and orchestration replay; no new dispatch or customer accounting occurs.
async def test_repeated_http_arrivals_share_only_the_logical_request(monkeypatch, audit_db):
    """Exercise real admission and orchestration replay; no new dispatch or customer accounting occurs."""

    # 复用真实实现 app.domains.accounting，避免在本模块复制其规则
    from app.domains.accounting import gateway_production

    # 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
    from app.domains.accounting.gateway_runtime import GatewayStateMachine, RequestLifecycleStatus

    # 调用 common 获取 (_, _, _, services)，供后续业务分支继续处理。
    _, _, _, services = common()
    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(
        status="accounted",
        request_id="req-existing",
        request_payload_hash=admission.request_payload_hash({"model": "gpt", "messages": []}),
    )
    # 调用 Session 获取 session，供后续业务分支继续处理。
    session = Session(results=[Result(scalar=existing), Result(scalar=existing)])
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission.SecurityService, "check_ip_whitelist", AsyncMock(return_value={"passed": True}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(admission, "validate_content", AsyncMock(return_value={"model": "gpt"}))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        gateway_production,
        "request_state_from_model",
        lambda row, _: SimpleNamespace(
            request_id=row.request_id,
            status=RequestLifecycleStatus.ACCOUNTED,
            failure_code=None,
            response_snapshot={"reply": "saved"},
        ),
    )
    # 准备 (lifecycle, upstream)，作为当前流程的中间状态或输出数据。
    lifecycle, upstream = AsyncMock(), AsyncMock()
    # 准备 runtime，作为当前流程的中间状态或输出数据。
    runtime = {
        "gateway_admission": admission.ProductionGatewayAdmission(Factory(session), services),
        "gateway_state_machine": GatewayStateMachine(lifecycle, upstream),
        "user_request_limiter": services["user_request_limiter"],
    }
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(proxy_api, "build_runtime", AsyncMock(return_value=runtime))
    # 遍历 range(2)，逐项执行当前集合的处理逻辑。
    for _ in range(2):
        # 调用 post 获取 response，供后续业务分支继续处理。
        response = await post(
            headers={"Authorization": "Bearer SECRET", "Idempotency-Key": "same"},
            content=b'{"model":"gpt","messages":[]}',
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert response.status_code == 200
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 调用 rows 获取 entries，供后续业务分支继续处理。
    entries = await rows(audit_db)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(entries) == 2 and len({row.id for row in entries}) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    # 幂等重放在内容审核之前返回；HTTP审计仍各自独立，但不会制造审核调用。
    assert all(row.validation_request_id is None for row in entries)
    # 核对 repeated_http_arrivals_share_only_the_logical_request 的调用或失败契约，防止仅返回成功而漏验副作用
    admission.validate_content.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert all(row.request_id == "req-existing" and row.replayed and row.status == "completed" for row in entries)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    lifecycle.admit.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    upstream.dispatch.assert_not_awaited()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await rows(audit_db, UsageRecord) == []


# 业务意图：Expose loss of audit persistence without changing already-defined gateway decisions.
async def test_complete_audit_outage_does_not_change_business_rejection(monkeypatch, audit_db, caplog):
    """Expose loss of audit persistence without changing already-defined gateway decisions."""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit, "persist", AsyncMock(side_effect=ConnectionError()))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit, "spool", lambda _: (_ for _ in ()).throw(OSError()))
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = await post(content=b"{}")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 401
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.headers["x-request-audit-recording"] == "unavailable"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "Request audit persistence unavailable" in caplog.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await rows(audit_db, Event) == []


# 业务意图：Tenant owners cannot see unidentified/other-tenant arrivals or raw linked evidence.
async def test_unidentified_visibility_roles_and_content_evidence_privacy(audit_db):
    """Tenant owners cannot see unidentified/other-tenant arrivals or raw linked evidence."""
    # 调用 post 完成当前阶段的外部交互或状态处理。
    await post(content=b"{}")
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 准备 original，作为当前流程的中间状态或输出数据。
    original = (await rows(audit_db, Event))[0]
    # 遍历 (7, 8)，逐项执行当前集合的处理逻辑。
    for enterprise in (7, 8):
        # 调用 persist 完成当前阶段的外部交互或状态处理。
        await audit.persist(
            {
                **original.snapshot,
                "id": str(enterprise) * 32,
                "enterprise_id": enterprise,
                "validation_request_id": f"req-{enterprise}",
            }
        )
    # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
    await audit.run_request_audit_pass()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with audit_db() as db:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(private_event(7, 7, "input", "block"))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    app.include_router(api.router)

    # 验证 database 场景，覆盖预期结果与失败语义。
    async def database():
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with audit_db() as db:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield db

    # 准备 app.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[api.get_db] = database
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 遍历 [('admin', 3), ('enterprise_owner', 1), ('employee', 0)]，逐项执行当前集合的处理逻辑。
        for role, expected in [("admin", 3), ("enterprise_owner", 1), ("employee", 0)]:
            # 准备 app.dependency_overrides[get_current_user]，作为当前流程的中间状态或输出数据。
            app.dependency_overrides[get_current_user] = lambda role=role: SimpleNamespace(
                enterprise_id=7,
                is_admin=lambda: role == "admin",
                is_enterprise_owner=lambda: role == "enterprise_owner",
            )
            # 调用 get 获取 response，供后续业务分支继续处理。
            response = await client.get("/api/v1/request-audit")
            # 根据 role == 'employee' 选择对应业务分支。
            if role == "employee":
                # 保证内部不变量成立，避免无效状态继续传播。
                assert response.status_code == 403
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert response.json()["data"]["total"] == expected
                # 调用 get 获取 detail，供后续业务分支继续处理。
                detail = await client.get("/api/v1/request-audit/" + "7" * 32)
                # 保证内部不变量成立，避免无效状态继续传播。
                assert detail.json()["data"]["content_events"][0]["action"] == "block"
                # 保证内部不变量成立，避免无效状态继续传播。
                assert "AUDIT_PRIVATE" not in detail.text
                # 根据 role == 'enterprise_owner' 选择对应业务分支。
                if role == "enterprise_owner":
                    # 调用 get 获取 denied，供后续业务分支继续处理。
                    denied = await client.get("/api/v1/request-audit/" + "8" * 32 + "?enterprise_id=8")
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert denied.json()["code"] == 404
