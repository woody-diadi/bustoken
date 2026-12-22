"""BUG-25：全字段防篡改、数据库读回及真实热/温/冷归档的一致性回归。"""

# 模块说明：实现 test_audit_hash_integrity 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 deepcopy 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
from copy import deepcopy

# 装配 UTC, datetime, timedelta, timezone 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta, timezone

# 装配 Path 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_audit_hash_integrity 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.archival，避免在本模块复制其规则
from app.domains.archival import runtime as archival_runtime

# 复用真实实现 app.domains.archival.models，避免在本模块复制其规则
from app.domains.archival.models import ArchiveManifest

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用真实实现 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import audit_compliance, audit_service

# 复用真实实现 app.domains.platform.services.audit_compliance，避免在本模块复制其规则
from app.domains.platform.services.audit_compliance import AuditEntry

# 复用真实实现 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import (
    AUDIT_HASH_CANONICALIZATION_VERSION,
    AUDIT_HASH_FIELDS,
    AuditHashError,
    compute_log_hash,
    verify_chain_integrity,
)

# 复用真实实现 test.unit.test_audit_compliance，避免在本模块复制其规则
from test.unit.test_audit_compliance import _entry, _run, _Session


# 调用 datetime 获取 RECORDED_AT，供后续业务分支继续处理。
RECORDED_AT = datetime(2026, 8, 1, 12, 30, 1, 123456)
# 准备 NEW_FIELDS，作为当前流程的中间状态或输出数据。
NEW_FIELDS = (
    ("response_status", 200),
    ("response_time_ms", 0),
    ("trace_id", "changed-trace"),
    ("user_agent", "changed-agent"),
)
# 准备 FIELD_CHANGES，作为当前流程的中间状态或输出数据。
FIELD_CHANGES = {
    "id": 99,
    "user_id": 9,
    "action": "changed-action",
    "target_type": "changed-target",
    "target_id": 9,
    "detail": {"result": "changed"},
    "ip_address": "203.0.113.99",
    "user_agent": "changed-agent",
    "response_status": 403,
    "response_time_ms": 0,
    "trace_id": "changed-trace",
    "enterprise_id": 9,
    "created_at": datetime(2026, 8, 1, 12, 0, 0, 1),
    "is_privileged": True,
    "resource_type": "changed-resource",
    "resource_id": "99",
    "action_detail": "changed-description",
    "comment": "changed-comment",
    "prev_hash": "0" * 64,
    "canonicalization_version": "audit-hash-v2",
}


# 业务意图：完整链通过，修改中间记录的哈希会同时暴露自身错误和下一条断链。
def test_multi_record_chain_preserves_links_and_reports_first_broken_record() -> None:
    """完整链通过，修改中间记录的哈希会同时暴露自身错误和下一条断链。"""
    # 调用 _entry 获取 first，供后续业务分支继续处理。
    first = _entry()
    # 调用 _entry 获取 second，供后续业务分支继续处理。
    second = _entry(log_id=2, prev_hash=first.data["log_hash"])
    # 调用 _entry 获取 third，供后续业务分支继续处理。
    third = _entry(log_id=3, prev_hash=second.data["log_hash"])
    # 准备 logs，作为当前流程的中间状态或输出数据。
    logs = [SimpleNamespace(**entry.data) for entry in (first, second, third)]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify_chain_integrity([]) == (True, None, [])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert verify_chain_integrity(logs) == (True, None, [])
    # 准备 logs[1].log_hash，作为当前流程的中间状态或输出数据。
    logs[1].log_hash = "0" * 64
    # 调用 verify_chain_integrity 获取 (valid, broken_index, errors)，供后续业务分支继续处理。
    valid, broken_index, errors = verify_chain_integrity(logs)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not valid and broken_index == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [(error["log_id"], error["error"]) for error in errors] == [
        (2, "hash_mismatch"),
        (3, "prev_hash_mismatch"),
    ]


# 业务意图：逐项改变原值并保留原哈希；普通及三层合规校验必须定位到对应记录。
@pytest.mark.parametrize("storage_tier", ["hot", "warm", "cold"])
@pytest.mark.parametrize("field,value", FIELD_CHANGES.items())
async def test_every_protected_field_is_checked_by_both_verifiers(
    monkeypatch: pytest.MonkeyPatch, storage_tier: str, field: str, value: Any
) -> None:
    """逐项改变原值并保留原哈希；普通及三层合规校验必须定位到对应记录。"""
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = _entry().data
    # 准备 original_hash，作为当前流程的中间状态或输出数据。
    original_hash = data["log_hash"]
    # 准备 data[field]，作为当前流程的中间状态或输出数据。
    data[field] = value
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(FIELD_CHANGES) == set(AUDIT_HASH_FIELDS)
    # 调用 verify_chain_integrity 获取 (valid, broken_index, errors)，供后续业务分支继续处理。
    valid, broken_index, errors = verify_chain_integrity([SimpleNamespace(**data)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not valid and broken_index == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert errors[-1]["log_id"] == data["id"]
    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "unsupported_hash_version" if field == "canonicalization_version" else "hash_mismatch"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert errors[-1]["error"] == code
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        audit_compliance,
        "load_audit_entries",
        AsyncMock(return_value=([AuditEntry(data["id"], storage_tier, data)], [])),
    )
    # 调用 _run 获取 run，供后续业务分支继续处理。
    run = _run()
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(_Session(), run)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.status == "failed" and run.broken_records == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.result_detail["errors"][-1]["error"] == code
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.result_detail["errors"][-1]["log_id"] == data["id"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["log_hash"] == original_hash


# 业务意图：None、空对象/数组/字符串、数值及布尔值不会被 or 默认值合并。
@pytest.mark.parametrize("field", ["detail", "target_id", "is_privileged", "trace_id", "response_time_ms"])
def test_hash_preserves_null_empty_values_and_json_types(field: str) -> None:
    """None、空对象/数组/字符串、数值及布尔值不会被 or 默认值合并。"""
    # 准备 hashes，作为当前流程的中间状态或输出数据。
    hashes = {compute_log_hash({**_entry().data, field: value}) for value in (None, {}, [], "", 0, 0.0, False, "0")}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(hashes) == 8


# 业务意图：数据库 naive UTC、时区时间和冷文件 ISO 时间等价，微秒改动仍能被发现。
def test_canonicalization_normalizes_utc_and_json_order_without_losing_precision() -> None:
    """数据库 naive UTC、时区时间和冷文件 ISO 时间等价，微秒改动仍能被发现。"""
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = _entry().data
    # 准备 data['created_at']，作为当前流程的中间状态或输出数据。
    data["created_at"] = RECORDED_AT
    # 准备 data['detail']，作为当前流程的中间状态或输出数据。
    data["detail"] = {"中文": [None, False, 0, ""], "nested": {"b": 2, "a": 1}}
    # 调用 compute_log_hash 获取 expected，供后续业务分支继续处理。
    expected = compute_log_hash(data)
    # 遍历 (RECORDED_AT.replace(tzinfo=timezone.utc), RECORDED_AT.replace(tzinfo=t…，逐项执行当前集合的处理逻辑。
    for timestamp in (
        RECORDED_AT.replace(tzinfo=UTC),
        RECORDED_AT.replace(tzinfo=UTC).astimezone(timezone(timedelta(hours=8))),
        "2026-08-01T12:30:01.123456Z",
        "2026-08-01T20:30:01.123456+08:00",
    ):
        # 准备 equivalent，作为当前流程的中间状态或输出数据。
        equivalent = {
            **data,
            "created_at": timestamp,
            "detail": {"nested": {"a": 1, "b": 2}, "中文": [None, False, 0, ""]},
        }
        # 保证内部不变量成立，避免无效状态继续传播。
        assert compute_log_hash(equivalent) == expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compute_log_hash({**data, "created_at": RECORDED_AT + timedelta(microseconds=1)}) != expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compute_log_hash({**data, "created_at": None}) != expected
    # 保证内部不变量成立，避免无效状态继续传播。
    assert data["created_at"] == RECORDED_AT


# 业务意图：不猜测旧版本算法，不抛出任务级异常；结果包含记录 ID 和明确原因。
@pytest.mark.parametrize("version", [None, "", "audit-hash-v1", "audit-hash-v2", "audit-hash-v99"])
async def test_unknown_or_missing_versions_fail_explicitly(
    monkeypatch: pytest.MonkeyPatch, version: str | None
) -> None:
    """不猜测旧版本算法，不抛出任务级异常；结果包含记录 ID 和明确原因。"""
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = _entry().data
    # 根据 version is None 选择对应业务分支。
    if version is None:
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del data["canonicalization_version"]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 data['canonicalization_version']，作为当前流程的中间状态或输出数据。
        data["canonicalization_version"] = version
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AuditHashError, match="unsupported_hash_version"):
        # 调用 compute_log_hash 完成当前阶段的外部交互或状态处理。
        compute_log_hash(data)
    # 调用 verify_chain_integrity 获取 (valid, _, errors)，供后续业务分支继续处理。
    valid, _, errors = verify_chain_integrity([SimpleNamespace(**data)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not valid and errors == [{"index": 0, "log_id": 1, "error": "unsupported_hash_version"}]
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        audit_compliance, "load_audit_entries", AsyncMock(return_value=([AuditEntry(1, "cold", data)], []))
    )
    # 调用 _run 获取 run，供后续业务分支继续处理。
    run = _run()
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(_Session(), run)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.status == "failed" and run.broken_records == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.result_detail["first_error"] == {
        "log_id": 1,
        "error": "unsupported_hash_version",
        "storage_tier": "cold",
    }


# 业务意图：缺少字段、非法时间及非法 JSON 返回校验失败，错误中不包含审计原文。
@pytest.mark.parametrize("case", ["missing_field", "bad_timestamp", "non_json", "nan"])
async def test_malformed_hash_payload_is_a_controlled_failure(monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """缺少字段、非法时间及非法 JSON 返回校验失败，错误中不包含审计原文。"""
    # 准备 data，作为当前流程的中间状态或输出数据。
    data = _entry().data
    # 根据 case == 'missing_field' 选择对应业务分支。
    if case == "missing_field":
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del data["trace_id"]
    # 根据 case == 'bad_timestamp' 选择对应业务分支。
    elif case == "bad_timestamp":
        # 准备 data['created_at']，作为当前流程的中间状态或输出数据。
        data["created_at"] = "private-invalid-timestamp"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 data['detail']，作为当前流程的中间状态或输出数据。
        data["detail"] = {"private-value": object() if case == "non_json" else float("nan")}
    # 调用 verify_chain_integrity 获取 (valid, _, errors)，供后续业务分支继续处理。
    valid, _, errors = verify_chain_integrity([SimpleNamespace(**data)])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not valid and errors[-1]["error"] == "invalid_hash_payload"
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        audit_compliance, "load_audit_entries", AsyncMock(return_value=([AuditEntry(1, "cold", data)], []))
    )
    # 调用 _run 获取 run，供后续业务分支继续处理。
    run = _run()
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(_Session(), run)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.status == "failed" and run.broken_records == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.result_detail["first_error"] == {"log_id": 1, "error": "invalid_hash_payload", "storage_tier": "cold"}


# 业务意图：只建立独立内存库的审计表，替换 SQLite 不支持的 MySQL 链头锁。
@pytest.fixture
async def audit_db(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """只建立独立内存库的审计表，替换 SQLite 不支持的 MySQL 链头锁。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with engine.begin() as connection:
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=[AuditLog.__table__, AuditLogArchive.__table__, ArchiveManifest.__table__]
                )
            )
        # 调用 SimpleNamespace 获取 head，供后续业务分支继续处理。
        head = SimpleNamespace(last_audit_id=None, last_hash=None, version=1)
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(audit_service, "_lock_chain_head", AsyncMock(return_value=head))
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(audit_service, "_now", lambda: RECORDED_AT)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield session
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：通过真实写入服务存储带四个遗漏字段、微秒及 JSON 边界值的合成记录。
async def write_audit(db: AsyncSession) -> int:
    """通过真实写入服务存储带四个遗漏字段、微秒及 JSON 边界值的合成记录。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await audit_service._write_single_audit(
        db,
        {
            "action": "auth.login",
            "response_status": 403,
            "response_time_ms": 123,
            "trace_id": "original-trace",
            "user_agent": "original-agent",
            "detail": {"result": "denied", "values": [None, False, 0, 0.0, "", {}, []]},
            "is_privileged": True,
        },
    )


# 业务意图：强制重新读库验证，不能借助会话缓存掩盖落库或归档导致的差异。
async def assert_stored_integrity(db: AsyncSession, *, valid: bool, tier: str, log_id: int) -> None:
    """强制重新读库验证，不能借助会话缓存掩盖落库或归档导致的差异。"""
    # 调用 expunge_all 完成当前阶段的外部交互或状态处理。
    db.expunge_all()
    # 调用 _run 获取 run，供后续业务分支继续处理。
    run = _run(include_archived=tier != "hot")
    # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
    await audit_compliance.execute_integrity_run(db, run)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.status == ("passed" if valid else "failed")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.total_records == 1 and getattr(run, f"{tier}_records") == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert run.broken_records == (0 if valid else 1)
    # 根据 not valid 选择对应业务分支。
    if not valid:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert run.result_detail["first_error"]["log_id"] == log_id
    # 根据 tier == 'hot' 选择对应业务分支。
    if tier == "hot":
        # 调用 verify_chain_integrity 获取 ordinary，供后续业务分支继续处理。
        ordinary = await audit_service.AuditService.verify_chain_integrity(db)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert ordinary["valid"] is valid
        # 保证内部不变量成立，避免无效状态继续传播。
        assert ordinary["broken_at"] == ([] if valid else [log_id])


# 业务意图：BUG-25 原始复现：改数据库四个字段而保留旧哈希，两种实际校验入口均应拒绝。
@pytest.mark.parametrize("field,value", [*NEW_FIELDS, ("canonicalization_version", "audit-hash-v2")])
async def test_writer_and_database_verifiers_detect_stored_changes(
    audit_db: AsyncSession, field: str, value: Any
) -> None:
    """BUG-25 原始复现：改数据库四个字段而保留旧哈希，两种实际校验入口均应拒绝。"""
    # 调用 write_audit 获取 log_id，供后续业务分支继续处理。
    log_id = await write_audit(audit_db)
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_db, valid=True, tier="hot", log_id=log_id)
    # 调用 get 获取 row，供后续业务分支继续处理。
    row = await audit_db.get(AuditLog, log_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row is not None and row.created_at == RECORDED_AT
    # 准备 old_hash，作为当前流程的中间状态或输出数据。
    old_hash = row.log_hash
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    setattr(row, field, value)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await audit_db.commit()
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_db, valid=False, tier="hot", log_id=log_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await audit_db.get(AuditLog, log_id)).log_hash == old_hash


# 业务意图：走真实迁表、冷文件写入和回灌；正常值始终通过，温层篡改归冷后仍被识别。
@pytest.mark.parametrize("field,value", NEW_FIELDS)
async def test_real_warm_and_cold_archival_preserve_and_verify_all_fields(
    audit_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, field: str, value: Any
) -> None:
    """走真实迁表、冷文件写入和回灌；正常值始终通过，温层篡改归冷后仍被识别。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", str(tmp_path / "cold"))
    # 调用 write_audit 获取 log_id，供后续业务分支继续处理。
    log_id = await write_audit(audit_db)
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_db, valid=True, tier="hot", log_id=log_id)
    # 调用 deepcopy 获取 original，供后续业务分支继续处理。
    original = deepcopy(audit_compliance._model_data(await audit_db.get(AuditLog, log_id)))
    # 准备 arguments，作为当前流程的中间状态或输出数据。
    arguments = {
        "enterprise_id": None,
        "cutoff": RECORDED_AT + timedelta(days=1),
        "batch_size": 10,
        "now": RECORDED_AT + timedelta(days=90),
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await archival_runtime._warm_audit_logs(audit_db, **arguments) == 1
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await audit_db.commit()
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_db, valid=True, tier="warm", log_id=log_id)
    # 调用 get 获取 archived，供后续业务分支继续处理。
    archived = await audit_db.get(AuditLogArchive, log_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_compliance._model_data(archived) == original
    # 保证内部不变量成立，避免无效状态继续传播。
    assert archived.canonicalization_version == AUDIT_HASH_CANONICALIZATION_VERSION
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await archival_runtime._cool_audit_logs(audit_db, configured_path="bug25", **arguments) == 1
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await audit_db.commit()
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_db, valid=True, tier="cold", log_id=log_id)
    # 调用 load_audit_entries 获取 (entries, errors)，供后续业务分支继续处理。
    entries, errors = await audit_compliance.load_audit_entries(
        audit_db, enterprise_id=None, start_at=None, end_at=None, include_archived=True
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not errors and entries[0].data[field] == original[field]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert compute_log_hash(entries[0].data) == original["log_hash"]
    # 恢复温层快照后改一个字段，重新走真实冷导出，单条审计哈希仍必须发现篡改。
    archived = await audit_db.get(AuditLogArchive, log_id)
    # 遍历 original.items()，逐项执行当前集合的处理逻辑。
    for name, original_value in original.items():
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        setattr(archived, name, original_value)
    # 准备 archived.storage_tier，作为当前流程的中间状态或输出数据。
    archived.storage_tier = "warm"
    # 准备 archived.manifest_id, archived.payload_sha256, archived.cold_exported_at，作为当前流程的中间状态或输出数据。
    archived.manifest_id = archived.payload_sha256 = archived.cold_exported_at = None
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    setattr(archived, field, value)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await audit_db.commit()
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_db, valid=False, tier="warm", log_id=log_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await archival_runtime._cool_audit_logs(audit_db, configured_path="bug25", **arguments) == 1
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await audit_db.commit()
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_db, valid=False, tier="cold", log_id=log_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await audit_db.scalar(select(AuditLog.id)) is None
