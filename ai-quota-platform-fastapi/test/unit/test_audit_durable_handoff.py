"""Persistent producer receipts, replay, retained stages, gaps and append ownership."""

# ruff: noqa: F811
import asyncio

# 装配 datetime 依赖，使 test_audit_durable_handoff 使用标准接口完成其职责
from datetime import datetime

# 装配 json 依赖，使 test_audit_durable_handoff 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_audit_durable_handoff 使用标准接口完成其职责
from pathlib import Path

# 装配 AsyncMock 依赖，使 test_audit_durable_handoff 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_audit_durable_handoff 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.event_context，避免在本模块复制其规则
from app.core.event_context import event_identity

# 复用真实实现 app.core.log_context，避免在本模块复制其规则
from app.core.log_context import get_trace_id, trace_id_context

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit_monitor as monitor

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry, RequestAuditEvent

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db, rows  # noqa: F401


# 定义函数 content_event，接收 enterprise
def content_event(enterprise=7):
    # 将 ContentValidationEvent、enterprise 交还调用方，作为 content_event 的处理结果
    return ContentValidationEvent(
        enterprise_id=enterprise,
        request_id="request-7",
        stage="input",
        tier="policy",
        event_type="validation_skipped",
        action="log",
    )


# 定义函数 stage，接收 identifier, sequence, status
def stage(identifier="a" * 32, sequence=1, status="started"):
    # 将 identifier、sequence、status 交还调用方，作为 stage 的处理结果
    return {
        "id": identifier,
        "sequence": sequence,
        "enterprise_id": 7,
        "trace_id": "trace-a",
        "protocol": "openai_chat",
        "stage": "arrival",
        "status": status,
        "created_at": "2026-10-23T12:00:00",
        "updated_at": "2026-10-23T12:00:00",
    }


# 验证 content_receipt_precedes_chain_and_replay_is_exact 场景，使用独立测试输入和断言
async def test_content_receipt_precedes_chain_and_replay_is_exact(audit_db):
    # 把资源使用限定在 audit_db() 内，退出时交还上下文管理器收尾
    async with audit_db() as db:
        # 等待 db.run_sync 完成 test_content_receipt_precedes_chain_and_replay_is_exact 此阶段的边界操作
        await db.run_sync(lambda session: Head.__table__.create(session.connection()))
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 为 content_receipt_precedes_chain_and_replay_is_exact 准备 event 场景数据
    event = content_event()
    # 为 content_receipt_precedes_chain_and_replay_is_exact 准备 occurred 场景数据
    occurred = datetime(2026, 10, 23, 1, 2, 3)
    # 为 content_receipt_precedes_chain_and_replay_is_exact 准备 event.created_at 场景数据
    event.created_at = occurred
    # 把资源使用限定在 trace_id_context('original-trace') 内，退出时交还上下文管理器收尾
    with trace_id_context("original-trace"):
        # 核对 integrity.enqueue_event、event 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
        assert await integrity.enqueue_event(event)
    # 核对 rows、audit_db、ContentValidationEvent 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert await rows(audit_db, ContentValidationEvent) == []
    # 为 content_receipt_precedes_chain_and_replay_is_exact 准备 (source,) 场景数据
    (source,) = await rows(audit_db, RequestAuditEvent)
    # 核对 source.snapshot 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert source.snapshot["trace_id"] == "original-trace"
    # 核对 source.projected_at 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert source.projected_at is None
    # Reusing a producer object after timeout preserves its first immutable evidence and trace.
    event.action = "block"
    # 把资源使用限定在 trace_id_context('different-trace') 内，退出时交还上下文管理器收尾
    with trace_id_context("different-trace"):
        # 核对 integrity.enqueue_event、event 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
        assert await integrity.enqueue_event(event)
    # 等待 audit.run_request_audit_pass 完成 test_content_receipt_precedes_chain_and_replay_is_exact 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 为 content_receipt_precedes_chain_and_replay_is_exact 准备 (sealed,) 场景数据
    (sealed,) = await rows(audit_db, ContentValidationEvent)
    # 核对 sealed.created_at、occurred、sealed.action 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert sealed.created_at == occurred and sealed.action == "log"
    # 核对 sealed.chain_sequence 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert sealed.chain_sequence == 1
    # 核对 integrity.record_status、sealed 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert integrity.record_status(sealed)["status"] == "record_valid"
    # 核对 sealed.metadata_json 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert sealed.metadata_json["audit_delivery"]["trace_id"] == "original-trace"
    # 核对 occurred.isoformat、sealed.metadata_json 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert sealed.metadata_json["audit_delivery"]["chained_at"] != occurred.isoformat()
    # 核对 rows、audit_db、RequestAuditEntry 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert await rows(audit_db, RequestAuditEntry) == []
    # 等待 audit.persist 完成 test_content_receipt_precedes_chain_and_replay_is_exact 此阶段的边界操作
    await audit.persist(source.snapshot)
    # 等待 audit.run_request_audit_pass 完成 test_content_receipt_precedes_chain_and_replay_is_exact 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 核对 len、rows、audit_db、ContentValidationEvent 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert len(await rows(audit_db, ContentValidationEvent)) == 1
    # 核对 len、rows、audit_db、RequestAuditEvent 满足 content_receipt_precedes_chain_and_replay_is_exact 的预期契约
    assert len(await rows(audit_db, RequestAuditEvent)) == 1


# 验证 consumer_crash_rolls_back_chain_and_ack_then_replays 场景，使用独立测试输入和断言
async def test_consumer_crash_rolls_back_chain_and_ack_then_replays(audit_db, monkeypatch):
    # 把资源使用限定在 audit_db() 内，退出时交还上下文管理器收尾
    async with audit_db() as db:
        # 等待 db.run_sync 完成 test_consumer_crash_rolls_back_chain_and_ack_then_replays 此阶段的边界操作
        await db.run_sync(lambda session: Head.__table__.create(session.connection()))
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 核对 integrity.enqueue_event、content_event 满足 consumer_crash_rolls_back_chain_and_ack_then_replays 的预期契约
    assert await integrity.enqueue_event(content_event())
    # 为 consumer_crash_rolls_back_chain_and_ack_then_replays 准备 original 场景数据
    original = integrity.consume_event

    # 定义异步函数 crash_after_append，接收 db, snapshot
    async def crash_after_append(db, snapshot):
        # 等待 original 完成 crash_after_append 此阶段的边界操作
        await original(db, snapshot)
        # 终止 crash_after_append 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("crash-before-ack")

    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as patch:
        # 为 consumer_crash_rolls_back_chain_and_ack_then_replays 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(integrity, "consume_event", crash_after_append)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 consumer_crash_rolls_back_chain_and_ack_then_replays 通过
        with pytest.raises(RuntimeError, match="crash-before-ack"):
            # 等待 audit.run_request_audit_pass 完成 test_consumer_crash_rolls_back_chain_and_ack_then_replays 此阶段的边界操作
            await audit.run_request_audit_pass()
    # 核对 rows、audit_db、ContentValidationEvent 满足 consumer_crash_rolls_back_chain_and_ack_then_replays 的预期契约
    assert await rows(audit_db, ContentValidationEvent) == []
    # 为 consumer_crash_rolls_back_chain_and_ack_then_replays 准备 (source,) 场景数据
    (source,) = await rows(audit_db, RequestAuditEvent)
    # 核对 source.projected_at 满足 consumer_crash_rolls_back_chain_and_ack_then_replays 的预期契约
    assert source.projected_at is None
    # 等待 audit.run_request_audit_pass 完成 test_consumer_crash_rolls_back_chain_and_ack_then_replays 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 核对 len、rows、audit_db、ContentValidationEvent 满足 consumer_crash_rolls_back_chain_and_ack_then_replays 的预期契约
    assert len(await rows(audit_db, ContentValidationEvent)) == 1


# 验证 out_of_order_retains_raw_history_and_never_regresses_projection 场景，使用独立测试输入和断言
async def test_out_of_order_retains_raw_history_and_never_regresses_projection(audit_db):
    # 为 out_of_order_retains_raw_history_and_never_regresses_projection 准备 newest 场景数据
    newest = audit.envelope(stage(sequence=3, status="completed"))
    # 等待 audit.persist 完成 test_out_of_order_retains_raw_history_and_never_regresses_projection 此阶段的边界操作
    await audit.persist(newest)
    # 等待 audit.run_request_audit_pass 完成 test_out_of_order_retains_raw_history_and_never_regresses_projection 此阶段的边界操作
    await audit.run_request_audit_pass()
    # 逐轮处理 此处限定的输入，使 test_out_of_order_retains_raw_history_and_never_regresses_projection 按声明的范围推进
    for sequence in (2, 1):
        # 等待 audit.persist 完成 test_out_of_order_retains_raw_history_and_never_regresses_projection 此阶段的边界操作
        await audit.persist(audit.envelope(stage(sequence=sequence)))
        # 等待 audit.run_request_audit_pass 完成 test_out_of_order_retains_raw_history_and_never_regresses_projection 此阶段的边…
        await audit.run_request_audit_pass()
    # 为 out_of_order_retains_raw_history_and_never_regresses_projection 准备 (entry,) 场景数据
    (entry,) = await rows(audit_db)
    # 核对 entry.sequence、entry.status 满足 out_of_order_retains_raw_history_and_never_regresses_projection 的预期契约
    assert (entry.sequence, entry.status) == (3, "completed")
    # 为 out_of_order_retains_raw_history_and_never_regresses_projection 准备 history 场景数据
    history = await rows(audit_db, RequestAuditEvent)
    # 核对 sorted、item.sequence、history 满足 out_of_order_retains_raw_history_and_never_regresses_projection 的预期契约
    assert sorted(item.sequence for item in history) == [1, 2, 3]
    # 核对 all、item.projected_at、history 满足 out_of_order_retains_raw_history_and_never_regresses_projection 的预期契约
    assert all(item.projected_at for item in history)


# 验证 consumer_restores_each_trace_and_clears_batch_context 场景，使用独立测试输入和断言
async def test_consumer_restores_each_trace_and_clears_batch_context(audit_db, monkeypatch):
    # 把资源使用限定在 audit_db() 内，退出时交还上下文管理器收尾
    async with audit_db() as db:
        # 等待 db.run_sync 完成 test_consumer_restores_each_trace_and_clears_batch_context 此阶段的边界操作
        await db.run_sync(lambda session: Head.__table__.create(session.connection()))
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 逐轮处理 此处限定的输入，使 test_consumer_restores_each_trace_and_clears_batch_context 按声明的范围推进
    for trace in ("trace-one", "trace-two", ""):
        # 把资源使用限定在 trace_id_context(trace) 内，退出时交还上下文管理器收尾
        with trace_id_context(trace):
            # 等待 integrity.enqueue_event 完成 test_consumer_restores_each_trace_and_clears_batch_context 此阶段的边界操作
            await integrity.enqueue_event(content_event())
    # 为 consumer_restores_each_trace_and_clears_batch_context 准备 seen 场景数据
    seen = []
    # 为 consumer_restores_each_trace_and_clears_batch_context 准备 original 场景数据
    original = integrity.consume_event

    # 定义异步函数 observe，接收 db, snapshot
    async def observe(db, snapshot):
        # 通过 seen.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
        seen.append((get_trace_id(), event_identity()))
        # 等待 original 完成 observe 此阶段的边界操作
        await original(db, snapshot)

    # 为 consumer_restores_each_trace_and_clears_batch_context 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(integrity, "consume_event", observe)
    # 把资源使用限定在 trace_id_context('outer-job') 内，退出时交还上下文管理器收尾
    with trace_id_context("outer-job"):
        # 等待 audit.run_request_audit_pass 完成 test_consumer_restores_each_trace_and_clears_batch_context 此阶段的边界操作
        await audit.run_request_audit_pass()
        # 核对 get_trace_id、event_identity 满足 consumer_restores_each_trace_and_clears_batch_context 的预期契约
        assert get_trace_id() == "outer-job" and event_identity() == {}
    # 核对 trace、seen、_ 满足 consumer_restores_each_trace_and_clears_batch_context 的预期契约
    assert {trace for trace, _ in seen} == {"trace-one", "trace-two", ""}
    # 核对 all、identity、seen、_ 满足 consumer_restores_each_trace_and_clears_batch_context 的预期契约
    assert all(identity["event_id"] for _, identity in seen)
    # 核对 identity、seen、trace 满足 consumer_restores_each_trace_and_clears_batch_context 的预期契约
    assert [identity["trace_missing"] for trace, identity in seen if not trace] == [True]


# 验证 total_outage_continues_and_recovery_retains_gap 场景，使用独立测试输入和断言
async def test_total_outage_continues_and_recovery_retains_gap(audit_db, monkeypatch, caplog):
    # 为 total_outage_continues_and_recovery_retains_gap 准备 context 场景数据
    context = audit.AuditContext(stage(sequence=0))
    # 为 total_outage_continues_and_recovery_retains_gap 准备 token 场景数据
    token = audit.current.set(context)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
        with monkeypatch.context() as patch:
            # 为 total_outage_continues_and_recovery_retains_gap 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(audit, "persist", AsyncMock(side_effect=OSError("database offline")))
            # 为 total_outage_continues_and_recovery_retains_gap 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(audit, "spool", lambda _: (_ for _ in ()).throw(OSError("disk full")))
            # 等待 audit.emit 完成 test_total_outage_continues_and_recovery_retains_gap 此阶段的边界操作
            await audit.emit(stage="authentication")
            # 等待 audit.emit 完成 test_total_outage_continues_and_recovery_retains_gap 此阶段的边界操作
            await audit.emit(stage="upstream")
        # 核对 context.recording_failed、context.gap_count 满足 total_outage_continues_and_recovery_retains_gap 的预期契约
        assert context.recording_failed and context.gap_count == 2
        # 等待 audit.emit 完成 test_total_outage_continues_and_recovery_retains_gap 此阶段的边界操作
        await audit.emit(stage="response", status="completed")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 audit.current.reset 完成 test_total_outage_continues_and_recovery_retains_gap 此阶段的边界操作
        audit.current.reset(token)
    # 为 total_outage_continues_and_recovery_retains_gap 准备 (source,) 场景数据
    (source,) = await rows(audit_db, RequestAuditEvent)
    # 核对 source.snapshot 满足 total_outage_continues_and_recovery_retains_gap 的预期契约
    assert source.snapshot["_delivery"]["recording"] == {
        "gap_count": 2,
        "first_gap_sequence": 1,
        "last_gap_sequence": 2,
        "complete": False,
    }
    # 核对 monitor.audit_health_snapshot 满足 total_outage_continues_and_recovery_retains_gap 的预期契约
    assert monitor.audit_health_snapshot()["counts"]["gaps"] >= 2
    # 核对 caplog.text 满足 total_outage_continues_and_recovery_retains_gap 的预期契约
    assert "audit.recording.unavailable" in caplog.text
    # 核对 caplog.text 满足 total_outage_continues_and_recovery_retains_gap 的预期契约
    assert "audit.recording.gap" in caplog.text
    # 核对 monitor.audit_health_snapshot 满足 total_outage_continues_and_recovery_retains_gap 的预期契约
    assert monitor.audit_health_snapshot()["recording"] == "database"


# 验证 spool_identical_receipt_capacity_and_identity_conflict 场景，使用独立测试输入和断言
def test_spool_identical_receipt_capacity_and_identity_conflict(tmp_path, monkeypatch):
    # 为 spool_identical_receipt_capacity_and_identity_conflict 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 spool_identical_receipt_capacity_and_identity_conflict 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_MAX_FILES", 1)
    # 为 spool_identical_receipt_capacity_and_identity_conflict 准备 snapshot 场景数据
    snapshot = audit.envelope(stage())
    # 调用 audit.spool 完成 test_spool_identical_receipt_capacity_and_identity_conflict 此阶段的边界操作
    audit.spool(snapshot)
    # 调用 audit.spool 完成 test_spool_identical_receipt_capacity_and_identity_conflict 此阶段的边界操作
    audit.spool(json.loads(json.dumps(snapshot)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 spool_identical_receipt_capacity_and_identity_conflict 通过
    with pytest.raises(ValueError, match="identity_conflict"):
        # 调用 audit.spool 完成 test_spool_identical_receipt_capacity_and_identity_conflict 此阶段的边界操作
        audit.spool({**snapshot, "status": "different"})
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 spool_identical_receipt_capacity_and_identity_conflict 通过
    with pytest.raises(OSError, match="capacity_exhausted"):
        # 调用 audit.spool 完成 test_spool_identical_receipt_capacity_and_identity_conflict 此阶段的边界操作
        audit.spool(audit.envelope(stage(identifier="b" * 32)))
    # 核对 len、list、BinOp.glob、tmp_path 满足 spool_identical_receipt_capacity_and_identity_conflict 的预期契约
    assert len(list((tmp_path / "spool").glob("*.json"))) == 1


# 验证 two_spool_consumers_safely_redeliver_source 场景，使用独立测试输入和断言
async def test_two_spool_consumers_safely_redeliver_source(audit_db):
    # 为 two_spool_consumers_safely_redeliver_source 准备 snapshot 场景数据
    snapshot = audit.envelope(stage())
    # 调用 audit.spool 完成 test_two_spool_consumers_safely_redeliver_source 此阶段的边界操作
    audit.spool(snapshot)
    # Real SQLite serializes writes; MySQL claim/fencing coverage lives in the
    # independent integration suite, not an assertion that SQLite has SKIP LOCKED.
    await asyncio.gather(audit.run_request_audit_pass(), audit.run_request_audit_pass())
    # 核对 len、rows、audit_db、RequestAuditEvent 满足 two_spool_consumers_safely_redeliver_source 的预期契约
    assert len(await rows(audit_db, RequestAuditEvent)) == 1
    # 核对 len、rows、audit_db、RequestAuditEntry 满足 two_spool_consumers_safely_redeliver_source 的预期契约
    assert len(await rows(audit_db, RequestAuditEntry)) == 1


# 验证 header_describes_response_start_even_when_final_recording_fails 场景，使用独立测试输入和断言
async def test_header_describes_response_start_even_when_final_recording_fails(monkeypatch):

    # 复用真实实现 app.domains.integrations.request_audit_middleware，避免在本模块复制其规则
    from app.domains.integrations.request_audit_middleware import RequestAuditMiddleware

    # 为 header_describes_response_start_even_when_final_recording_fails 准备 sent 场景数据
    sent = []

    # 定义异步函数 app，接收 scope, receive, send
    async def app(scope, receive, send):
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # 等待 send 完成 app 此阶段的边界操作
        await send({"type": "http.response.body", "body": b"ok"})

    # 定义异步函数 send，接收 message
    async def send(message):
        # 通过 sent.append 维护 send 的阶段集合，使后续成员处理基于最新状态
        sent.append(message)

    # 为 header_describes_response_start_even_when_final_recording_fails 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", AsyncMock(side_effect=[None, OSError("final failed")]))
    # 为 header_describes_response_start_even_when_final_recording_fails 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "spool", lambda _: (_ for _ in ()).throw(OSError("full")))
    # 等待 RequestAuditMiddleware(…) 完成 test_header_describes_response_start_even_when_final_recording_fails 此阶段的边界操作
    await RequestAuditMiddleware(app)(
        {"type": "http", "method": "POST", "path": "/v1/chat/completions"}, AsyncMock(), send
    )
    # 为 header_describes_response_start_even_when_final_recording_fails 准备 headers 场景数据
    headers = dict(sent[0]["headers"])
    # 核对 headers 满足 header_describes_response_start_even_when_final_recording_fails 的预期契约
    assert headers[b"x-request-audit-recording"] == b"durable"
    # 核对 headers 满足 header_describes_response_start_even_when_final_recording_fails 的预期契约
    assert headers[b"x-request-audit-recording-at"] == b"response-start"
    # 核对 monitor.audit_health_snapshot 满足 header_describes_response_start_even_when_final_recording_fails 的预期契约
    assert monitor.audit_health_snapshot()["recording"] == "unavailable"
    # 核对 sent 满足 header_describes_response_start_even_when_final_recording_fails 的预期契约
    assert sent[1]["body"] == b"ok"


# 验证 spool_timeout_retains_worker_bound_until_actual_io_finishes 场景，使用独立测试输入和断言
async def test_spool_timeout_retains_worker_bound_until_actual_io_finishes(monkeypatch):

    # 装配 threading 依赖，使 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 使用标准接口完成其职责
    import threading

    # 为 spool_timeout_retains_worker_bound_until_actual_io_finishes 准备 (started, release) 场景数据
    started, release = threading.Event(), threading.Event()

    # 定义函数 slow_spool，接收 snapshot
    def slow_spool(snapshot):
        # 调用 started.set 完成 slow_spool 此阶段的边界操作
        started.set()
        # 调用 release.wait 完成 slow_spool 此阶段的边界操作
        release.wait(2)

    # 为 spool_timeout_retains_worker_bound_until_actual_io_finishes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "spool", slow_spool)
    # 为 spool_timeout_retains_worker_bound_until_actual_io_finishes 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_DB_TIMEOUT_SECONDS", 0.01)
    # 为 spool_timeout_retains_worker_bound_until_actual_io_finishes 准备 loop 场景数据
    loop = asyncio.get_running_loop()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 spool_timeout_retains_worker_bound_until_actual_io_finishes 通过
        with pytest.raises(TimeoutError):
            # 等待 audit._deliver_spool 完成 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 此阶段的边界操作
            await audit._deliver_spool(stage())
        # 核对 started.is_set 满足 spool_timeout_retains_worker_bound_until_actual_io_finishes 的预期契约
        assert started.is_set()
        # 为 spool_timeout_retains_worker_bound_until_actual_io_finishes 准备 active 场景数据
        active = audit._spool_tasks[loop]
        # 核对 len、active 满足 spool_timeout_retains_worker_bound_until_actual_io_finishes 的预期契约
        assert len(active) == 1
        # Simulate an exhausted bound without starting 64 real blocked workers.
        real = next(iter(active))
        # 按此处筛选与映射规则准备 placeholders，限定后续处理的数据范围
        placeholders = [loop.create_future() for _ in range(63)]
        # 通过 active.update 维护 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 的阶段集合，使后续成员处理基于最新状态
        active.update(placeholders)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 spool_timeout_retains_worker_bound_until_actual_io_finishes 通过
        with pytest.raises(RuntimeError, match="saturated"):
            # 等待 audit._deliver_spool 完成 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 此阶段的边界操作
            await audit._deliver_spool(stage())
        # 调用 active.difference_update 完成 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 此阶段的边界操作
        active.difference_update(placeholders)
        # 调用 release.set 完成 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 此阶段的边界操作
        release.set()
        # 求值 await real
        await real
        # 等待 asyncio.sleep 完成 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 此阶段的边界操作
        await asyncio.sleep(0)
        # 核对 loop、audit._spool_tasks 满足 spool_timeout_retains_worker_bound_until_actual_io_finishes 的预期契约
        assert loop not in audit._spool_tasks
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_spool_timeout_retains_worker_bound_until_actual_io_finishes 此阶段的边界操作
        release.set()


# 验证 outage_logs_are_rate_limited_and_counters_remain_exact 场景，使用独立测试输入和断言
def test_outage_logs_are_rate_limited_and_counters_remain_exact(monkeypatch, caplog):
    # 为 outage_logs_are_rate_limited_and_counters_remain_exact 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_notice_times", {})
    # 为 outage_logs_are_rate_limited_and_counters_remain_exact 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_incident_since", None)
    # 为 outage_logs_are_rate_limited_and_counters_remain_exact 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_state", "database")
    # 为 outage_logs_are_rate_limited_and_counters_remain_exact 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_last_notice", 0)
    # 为 outage_logs_are_rate_limited_and_counters_remain_exact 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor.settings, "REQUEST_AUDIT_ALERT_INTERVAL_SECONDS", 60)
    # 为 outage_logs_are_rate_limited_and_counters_remain_exact 准备 before 场景数据
    before = monitor.audit_health_snapshot(include_spool=False)["counts"].get("gaps", 0)
    # 逐轮处理 range，使 test_outage_logs_are_rate_limited_and_counters_remain_exact 按声明的范围推进
    for _ in range(8):
        # 调用 monitor.record_delivery 完成 test_outage_logs_are_rate_limited_and_counters_remain_exact 此阶段的边界操作
        monitor.record_delivery("unavailable", audit.envelope(stage()))
    # 核对 caplog.text.count 满足 outage_logs_are_rate_limited_and_counters_remain_exact 的预期契约
    assert caplog.text.count("audit.recording.unavailable") == 1
    # 核对 before、monitor.audit_health_snapshot 满足 outage_logs_are_rate_limited_and_counters_remain_exact 的预期契约
    assert monitor.audit_health_snapshot(include_spool=False)["counts"]["gaps"] == before + 8
    # 把资源使用限定在 caplog.at_level('INFO') 内，退出时交还上下文管理器收尾
    with caplog.at_level("INFO"):
        # 调用 monitor.record_delivery 完成 test_outage_logs_are_rate_limited_and_counters_remain_exact 此阶段的边界操作
        monitor.record_delivery("database", audit.envelope(stage()))
    # 核对 caplog.text.count 满足 outage_logs_are_rate_limited_and_counters_remain_exact 的预期契约
    assert caplog.text.count("audit.database.recovered") == 1


# 验证 flapping_preserves_incident_duration_without_notification_flood 场景，使用独立测试输入和断言
def test_flapping_preserves_incident_duration_without_notification_flood(monkeypatch, caplog):
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_notice_times", {})
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_incident_since", None)
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_incident_started", 0)
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_last_recovery", None)
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_pending_recovery", False)
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_state", "database")
    # 为 flapping_preserves_incident_duration_without_notification_flood 准备 clock 场景数据
    clock = [100.0]
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor.time, "monotonic", lambda: clock[0])
    # 为 flapping_preserves_incident_duration_without_notification_flood 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor.settings, "REQUEST_AUDIT_ALERT_INTERVAL_SECONDS", 60)
    # 把资源使用限定在 caplog.at_level('INFO') 内，退出时交还上下文管理器收尾
    with caplog.at_level("INFO"):
        # 调用 monitor.record_delivery 完成 test_flapping_preserves_incident_duration_without_notification_flood 此阶段的边界操作
        monitor.record_delivery("spool", stage())
        # 为 flapping_preserves_incident_duration_without_notification_flood 准备 started 场景数据
        started = monitor.audit_health_snapshot(include_spool=False)["incident_since"]
        # 为 flapping_preserves_incident_duration_without_notification_flood 准备 clock[0] 场景数据
        clock[0] = 110.0
        # 调用 monitor.record_delivery 完成 test_flapping_preserves_incident_duration_without_notification_flood 此阶段的边界操作
        monitor.record_delivery("unavailable", stage())
        # 为 flapping_preserves_incident_duration_without_notification_flood 准备 clock[0] 场景数据
        clock[0] = 115.0
        # 调用 monitor.record_delivery 完成 test_flapping_preserves_incident_duration_without_notification_flood 此阶段的边界操作
        monitor.record_delivery("spool", stage())
        # 核对 started、monitor.audit_health_snapshot 满足 flapping_preserves_incident_duration_without_notification_flood 的…
        assert monitor.audit_health_snapshot(include_spool=False)["incident_since"] == started
        # 为 flapping_preserves_incident_duration_without_notification_flood 准备 clock[0] 场景数据
        clock[0] = 120.0
        # 调用 monitor.record_delivery 完成 test_flapping_preserves_incident_duration_without_notification_flood 此阶段的边界操作
        monitor.record_delivery("database", stage())
        # 为 flapping_preserves_incident_duration_without_notification_flood 准备 recovery 场景数据
        recovery = monitor.audit_health_snapshot(include_spool=False)["last_recovery"]
        # 核对 started、recovery 满足 flapping_preserves_incident_duration_without_notification_flood 的预期契约
        assert recovery["since"] == started and recovery["duration_seconds"] == 20
        # 逐轮处理 此处限定的输入，使 test_flapping_preserves_incident_duration_without_notification_flood 按声明的范围推进
        for state in ("unavailable", "spool", "database") * 10:
            assert monitor.record_delivery(state, stage()) is not None  # Checkpoint still follows every transition.
    # 逐轮处理 此处限定的输入，使 test_flapping_preserves_incident_duration_without_notification_flood 按声明的范围推进
    for name in ("audit.spool.fallback", "audit.recording.unavailable", "audit.database.recovered"):
        # 核对 sum、name、record、caplog.records、getattr 满足 flapping_preserves_incident_duration_without_notification_flood …
        assert sum(getattr(record, "event", None) == name for record in caplog.records) == 1
    # 为 flapping_preserves_incident_duration_without_notification_flood 准备 clock[0] 场景数据
    clock[0] = 180
    # 把资源使用限定在 caplog.at_level('INFO') 内，退出时交还上下文管理器收尾
    with caplog.at_level("INFO"):
        # 调用 monitor.record_delivery 完成 test_flapping_preserves_incident_duration_without_notification_flood 此阶段的边界操作
        monitor.record_delivery("database", stage())
    # 核对 sum、record、caplog.records、getattr 满足 flapping_preserves_incident_duration_without_notification_flood 的预期契约
    assert sum(getattr(record, "event", None) == "audit.database.recovered" for record in caplog.records) == 2


# 验证 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 场景，使用独立测试输入和断言
async def test_stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers(monkeypatch, tmp_path):

    # 装配 threading 依赖，使 test_stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 使用标准接口完成其职责
    import threading

    # 为 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 准备 (started, release) 场景数据
    started, release = threading.Event(), threading.Event()

    # 定义函数 stalled，接收 data, directory
    def stalled(data, directory):
        # 调用 started.set 完成 stalled 此阶段的边界操作
        started.set()
        # 调用 release.wait 完成 stalled 此阶段的边界操作
        release.wait(2)

    # 为 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_write_status", stalled)
    # 为 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(monitor, "_state", "unknown")
    # 为 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", AsyncMock())
    # 为 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path))
    # 为 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 准备 loop 场景数据
    loop = asyncio.get_running_loop()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 asyncio.wait_for、audit.deliver、audit.envelope、stage 满足 stalled_monitor_checkpoint_never_holds_delivery_or_…
        assert await asyncio.wait_for(audit.deliver(audit.envelope(stage())), 0.1) == "database"
        # 逐轮处理 range，使 test_stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 按声明的范围推进
        for _ in range(20):
            # 等待 asyncio.wait_for 完成 test_stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 此阶段的边界操作
            await asyncio.wait_for(monitor.observe_delivery("unavailable", stage()), 0.1)
            # 等待 asyncio.wait_for 完成 test_stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 此阶段的边界操作
            await asyncio.wait_for(monitor.observe_delivery("database", stage()), 0.1)
        # 核对 len、task、asyncio.all_tasks、task.get_name 满足 stalled_monitor_checkpoint_never_holds_delivery_or_queues_work…
        assert len([task for task in asyncio.all_tasks() if task.get_name() == "audit-monitor-checkpoint"]) == 1
        # 核对 loop、monitor._checkpoint_tasks 满足 stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 的预期契约
        assert loop in monitor._checkpoint_tasks
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_stalled_monitor_checkpoint_never_holds_delivery_or_queues_workers 此阶段的边界操作
        release.set()
        # 依据 loop、monitor._checkpoint_tasks 区分处理路径，保证 test_stalled_monitor_checkpoint_never_holds_delivery_or_queues_wo…
        if loop in monitor._checkpoint_tasks:
            # 求值 await monitor._checkpoint_tasks[loop]
            await monitor._checkpoint_tasks[loop]


# 验证 spool_permission_error_preserves_business_outcome 场景，使用独立测试输入和断言
async def test_spool_permission_error_preserves_business_outcome(monkeypatch, tmp_path):
    # 为 spool_permission_error_preserves_business_outcome 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", AsyncMock(side_effect=ConnectionError("offline")))
    # 为 spool_permission_error_preserves_business_outcome 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "forbidden"))
    # 为 spool_permission_error_preserves_business_outcome 准备 original 场景数据
    original = Path.mkdir

    # 定义函数 deny_spool，接收 path
    def deny_spool(path, *args, **kwargs):
        # 用 path.name 守住此处前置约束，不满足合法路径时立即拒绝继续
        if path.name == "forbidden":
            # 终止 deny_spool 此条失败路径，将异常交给调用方决定后续处理
            raise PermissionError("permission denied")
        # 将 original、path、args、kwargs 交还调用方，作为 deny_spool 的处理结果
        return original(path, *args, **kwargs)

    # 为 spool_permission_error_preserves_business_outcome 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(Path, "mkdir", deny_spool)
    # 核对 audit.deliver、audit.envelope、stage 满足 spool_permission_error_preserves_business_outcome 的预期契约
    assert await audit.deliver(audit.envelope(stage())) == "unavailable"
    # 核对 monitor.audit_health_snapshot 满足 spool_permission_error_preserves_business_outcome 的预期契约
    assert monitor.audit_health_snapshot(include_spool=False)["recording"] == "unavailable"


# 验证 request_projection_runs_under_each_original_trace 场景，使用独立测试输入和断言
async def test_request_projection_runs_under_each_original_trace(audit_db, monkeypatch):
    # 逐轮处理 enumerate，使 test_request_projection_runs_under_each_original_trace 按声明的范围推进
    for index, trace in enumerate(("trace-one", "trace-two", "")):
        # 等待 audit.persist 完成 test_request_projection_runs_under_each_original_trace 此阶段的边界操作
        await audit.persist(audit.envelope({**stage(identifier=str(index) * 32), "trace_id": trace}))
    # 保留 observed 的实际执行结果，供 request_projection_runs_under_each_original_trace 核对行为
    observed = []
    # 为 request_projection_runs_under_each_original_trace 准备 original 场景数据
    original = audit.project_snapshots

    # 定义异步函数 project，接收 db, snapshots
    async def project(db, snapshots):
        # 通过 observed.append 维护 project 的阶段集合，使后续成员处理基于最新状态
        observed.append((get_trace_id(), [item["trace_id"] for item in snapshots]))
        # 等待 original 完成 project 此阶段的边界操作
        await original(db, snapshots)

    # 为 request_projection_runs_under_each_original_trace 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "project_snapshots", project)
    # 把资源使用限定在 trace_id_context('consumer-job') 内，退出时交还上下文管理器收尾
    with trace_id_context("consumer-job"):
        # 等待 audit.run_request_audit_pass 完成 test_request_projection_runs_under_each_original_trace 此阶段的边界操作
        await audit.run_request_audit_pass()
        # 核对 get_trace_id 满足 request_projection_runs_under_each_original_trace 的预期契约
        assert get_trace_id() == "consumer-job"
    # 核对 len、observed 满足 request_projection_runs_under_each_original_trace 的预期契约
    assert len(observed) == 3
    # 核对 all、observed、trace、values、value 满足 request_projection_runs_under_each_original_trace 的预期契约
    assert all(all(value == trace for value in values) for trace, values in observed)
