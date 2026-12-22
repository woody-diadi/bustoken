"""Current writes remain usable without retired archival, progress, lease or OA shapes."""

# 装配 datetime, timedelta 依赖，使 test_current_persistence_contracts 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 SimpleNamespace 依赖，使 test_current_persistence_contracts 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_current_persistence_contracts 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_current_persistence_contracts 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.background.claims，避免在本模块复制其规则
from app.background.claims import parse_time, utc_text

# 复用真实实现 app.domains.archival.policy，避免在本模块复制其规则
from app.domains.archival.policy import ArchivePolicy

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, payload_hash

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import oa_offboarding

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import local_inference_worker

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import LocalInferenceModelSync


# 验证 archival_uses_only_current_path_field 场景，使用独立测试输入和断言
def test_archival_uses_only_current_path_field():
    # 核对 ArchivePolicy.from_config(…).cold_export_path、ArchivePolicy.from… 满足 archival_uses_only_current_path_field 的预期…
    assert ArchivePolicy.from_config({"cold_audit_export_path": "retired"}).cold_export_path == ""
    # 核对 ArchivePolicy.from_config(…).cold_export_path、ArchivePolicy.from… 满足 archival_uses_only_current_path_field 的预期…
    assert ArchivePolicy.from_config({"cold_data_export_path": "current"}).cold_export_path == "current"
    # 核对 ArchivePolicy.from_config(…).cold_export_path、ArchivePolicy.from… 满足 archival_uses_only_current_path_field 的预期…
    assert (
        ArchivePolicy.from_config({"cold_audit_export_path": "retired", "cold_data_export_path": ""}).cold_export_path
        == ""
    )


# 验证 database_progress_round_trips_through_current_utc_writer 场景，使用独立测试输入和断言
def test_database_progress_round_trips_through_current_utc_writer():
    # MySQL naive UTC is normalized by the writer before becoming persisted JSON.
    database_now = datetime(2026, 10, 24, 12, 30, 1, 123456)
    # 核对 database_now、parse_time、utc_text 满足 database_progress_round_trips_through_current_utc_writer 的预期契约
    assert parse_time(utc_text(database_now)) == database_now
    # 核对 database_now、parse_time 满足 database_progress_round_trips_through_current_utc_writer 的预期契约
    assert parse_time("2026-10-24T20:30:01.123456+08:00") == database_now
    # 核对 parse_time、database_now.isoformat 满足 database_progress_round_trips_through_current_utc_writer 的预期契约
    assert parse_time(database_now.isoformat()) is None
    # 核对 parse_time 满足 database_progress_round_trips_through_current_utc_writer 的预期契约
    assert parse_time("2026-10-24") is None
    # 核对 parse_time 满足 database_progress_round_trips_through_current_utc_writer 的预期契约
    assert parse_time(None) is None
    # 核对 parse_time 满足 database_progress_round_trips_through_current_utc_writer 的预期契约
    assert parse_time("invalid") is None


# 验证 model_sync_claims_queued_and_expired_current_leases_only 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_model_sync_claims_queued_and_expired_current_leases_only(tmp_path, monkeypatch):
    # 为 model_sync_claims_queued_and_expired_current_leases_only 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///" + str(tmp_path / "claims.sqlite"))
    # 为 model_sync_claims_queued_and_expired_current_leases_only 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 model_sync_claims_queued_and_expired_current_leases_only 准备 now 场景数据
    now = datetime(2026, 10, 24, 12)
    # 为 model_sync_claims_queued_and_expired_current_leases_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(local_inference_worker, "_now", lambda: now)
    # 为 model_sync_claims_queued_and_expired_current_leases_only 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(local_inference_worker, "async_session", sessions)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 test_model_sync_claims_queued_and_expired_current_leases_only 此阶段的边界操作
            await connection.run_sync(lambda sync: LocalInferenceModelSync.__table__.create(sync))
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as session:
            # 逐轮处理 now、timedelta，使 test_model_sync_claims_queued_and_expired_current_leases_only 按声明的范围推进
            for identifier, status, expiry in (
                (1, "queued", None),
                (2, "running", now - timedelta(seconds=1)),
                (3, "running", now + timedelta(seconds=60)),
                (4, "running", None),
            ):
                # 通过 session.add 维护 test_model_sync_claims_queued_and_expired_current_leases_only 的阶段集合，使后续成员处理基于最新状态
                session.add(
                    LocalInferenceModelSync(
                        id=identifier,
                        scope="system",
                        scope_key="system",
                        target_type="account",
                        target_id=1,
                        requested_by_user_id=1,
                        status=status,
                        started_at=now - timedelta(days=1),
                        claim_token="old-claim" if expiry is not None else None,
                        claim_expires_at=expiry,
                    )
                )
        # 为 model_sync_claims_queued_and_expired_current_leases_only 准备 claims 场景数据
        claims = await local_inference_worker._claim_model_sync_tasks(limit=10)
        # 核对 identifier、claims、_ 满足 model_sync_claims_queued_and_expired_current_leases_only 的预期契约
        assert {identifier for identifier, _ in claims} == {1, 2}
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
            rows = {row.id: row for row in (await session.scalars(select(LocalInferenceModelSync))).all()}
        # 逐轮处理 claims，使 test_model_sync_claims_queued_and_expired_current_leases_only 按声明的范围推进
        for identifier, token in claims:
            # 核对 rows[索引].status、rows、identifier 满足 model_sync_claims_queued_and_expired_current_leases_only 的预期契约
            assert rows[identifier].status == "running"
            # 核对 rows[索引].claim_token、token、rows、identifier 满足 model_sync_claims_queued_and_expired_current_leases_only…
            assert rows[identifier].claim_token == token
            # 核对 rows[索引].claim_expires_at、now、rows、identifier 满足 model_sync_claims_queued_and_expired_current_leases_o…
            assert rows[identifier].claim_expires_at > now
        # 核对 rows[索引].claim_token、rows 满足 model_sync_claims_queued_and_expired_current_leases_only 的预期契约
        assert rows[3].claim_token == "old-claim"
        # 核对 rows[索引].claim_token、rows[索引].claim_expires_at、rows 满足 model_sync_claims_queued_and_expired_current_leases…
        assert rows[4].claim_token is None and rows[4].claim_expires_at is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_model_sync_claims_queued_and_expired_current_leases_only 结束后继续占用该资源
        await engine.dispose()


# 验证 offboard_requires_original_full_payload_hash 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["draining", "success", "user_not_found"])
@pytest.mark.parametrize("recorded_hash", [None, "different"])
async def test_offboard_requires_original_full_payload_hash(status, recorded_hash):
    # 为 offboard_requires_original_full_payload_hash 准备 payload 场景数据
    payload = {"event_id": "current-event", "email": "employee@example.invalid"}
    # 为 offboard_requires_original_full_payload_hash 准备 row 场景数据
    row = SimpleNamespace(email=payload["email"], status=status, detail={"payload_hash": recorded_hash})
    # 为 offboard_requires_original_full_payload_hash 准备 session 场景数据
    session = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock(return_value=row))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 offboard_requires_original_full_payload_hash 通过
    with pytest.raises(GovernanceError) as failure:
        # 等待 oa_offboarding.process_offboard 完成 test_offboard_requires_original_full_payload_hash 此阶段的边界操作
        await oa_offboarding.process_offboard(session, enterprise_id=1, payload=payload, source_ip="127.0.0.1")
    # 核对 failure.value.code 满足 offboard_requires_original_full_payload_hash 的预期契约
    assert failure.value.code == "OA_EVENT_CONFLICT"
    # 核对 session.scalar.await_count 满足 offboard_requires_original_full_payload_hash 的预期契约
    assert session.scalar.await_count == 1


# 验证 offboard_current_terminal_replay_is_idempotent 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_offboard_current_terminal_replay_is_idempotent():
    # 为 offboard_current_terminal_replay_is_idempotent 准备 payload 场景数据
    payload = {"event_id": "current-event", "email": "employee@example.invalid"}
    # 为 offboard_current_terminal_replay_is_idempotent 准备 row 场景数据
    row = SimpleNamespace(email=payload["email"], status="success", detail={"payload_hash": payload_hash(payload)})
    # 为 offboard_current_terminal_replay_is_idempotent 准备 session 场景数据
    session = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock(return_value=row))
    # 核对 row、oa_offboarding.process_offboard、session、payload 满足 offboard_current_terminal_replay_is_idempotent 的预期契约
    assert (
        await oa_offboarding.process_offboard(session, enterprise_id=1, payload=payload, source_ip="127.0.0.1") is row
    )
    # 核对 session.scalar.await_count 满足 offboard_current_terminal_replay_is_idempotent 的预期契约
    assert session.scalar.await_count == 1
    # The current insert always writes the full hash before any user/key side effects.
    parameters = session.execute.await_args.args[0].compile().params
    # 核对 payload_hash、payload、parameters 满足 offboard_current_terminal_replay_is_idempotent 的预期契约
    assert parameters["detail"]["payload_hash"] == payload_hash(payload)
