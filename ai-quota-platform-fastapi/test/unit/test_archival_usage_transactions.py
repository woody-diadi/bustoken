"""CR-05: persisted usage hashes survive archival, rollback and replay."""

# Isolated SQLite and temporary cold files exercise persistence without touching business data.
from collections.abc import AsyncIterator

# 装配 datetime, timedelta 依赖，使 test_archival_usage_transactions 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 gzip 依赖，使 test_archival_usage_transactions 使用标准接口完成其职责
import gzip

# 装配 hashlib 依赖，使 test_archival_usage_transactions 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_archival_usage_transactions 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_archival_usage_transactions 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 test_archival_usage_transactions 使用标准接口完成其职责
from typing import Any

# Keep production ORM types, archive stages and commit boundaries in these regressions.
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用真实实现 app.domains.archival，避免在本模块复制其规则
from app.domains.archival import runtime

# 复用真实实现 app.domains.archival.models，避免在本模块复制其规则
from app.domains.archival.models import ArchiveManifest, UsageRecordArchive

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 test.unit.test_archival_runtime，避免在本模块复制其规则
from test.unit.test_archival_runtime import _usage_record


# UTC-naive cutoffs match the production archive worker's persisted time convention.
NOW = datetime(2026, 9, 19, 0, 0)
# 为 archival_usage_transactions 准备 CUTOFF 场景数据
CUTOFF = NOW - timedelta(days=30)
# Archival may change snapshots and tier metadata, but never these accounting identities or quantities.
FACT_FIELDS = (
    "id",
    "enterprise_id",
    "fact_payload_hash",
    "fact_key",
    "accounting_kind",
    "reversal_of_id",
    "replacement_of_id",
    "request_id",
    "provider_attempt_id",
    "quota_reservation_id",
    "quota_eq_amount",
    "request_count",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
    "reasoning_tokens",
)


@pytest.fixture
async def archive_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Provide real archive tables and transactions in a disposable database."""
    # Only archive-related tables are needed; this fixture does not claim MySQL lock/FK validation.
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'usage-archive.sqlite'}")

    @event.listens_for(engine.sync_engine, "connect")
    def register_functions(connection: Any, _record: Any) -> None:
        """Keep production CHECK expressions usable under SQLite."""
        # Function shims preserve existing constraints instead of removing them for the tests.
        connection.create_function("CHAR_LENGTH", 1, lambda value: len(value) if value is not None else None)
        # 调用 connection.create_function 完成 register_functions 此阶段的边界操作
        connection.create_function("GREATEST", -1, max)

    # 为 archive_db 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # Every production stage and its commit/rollback use this factory, never configured MySQL.
    monkeypatch.setattr(runtime, "async_session", factory)
    # 为 archive_db 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", str(tmp_path / "cold"))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 archive_db 此阶段的边界操作
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync,
                    tables=[
                        Enterprise.__table__,
                        UsageRecord.__table__,
                        ArchiveManifest.__table__,
                        UsageRecordArchive.__table__,
                    ],
                )
            )
        # 向调用方逐项交付 factory
        yield factory
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Release aiosqlite threads and handles even when a failure-injection assertion fails.
        await engine.dispose()


async def _snapshots(factory: async_sessionmaker[AsyncSession]) -> dict[int, dict[str, Any]]:
    """Read committed rows through a fresh session and retain their complete payloads."""
    # Fresh identity maps prove the assertions use persisted values rather than modified Python objects.
    async with factory() as session:
        # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
        rows = (await session.scalars(select(UsageRecord).order_by(UsageRecord.id))).all()
        # 将 row.id、rows、json.loads、runtime.serialize_model_payload 交还调用方，作为 _snapshots 的处理结果
        return {
            row.id: json.loads(runtime.serialize_model_payload(row, record_type="usage_record"))["record"]
            for row in rows
        }


async def _seed_usage(factory: async_sessionmaker[AsyncSession], pricing: str) -> dict[int, dict[str, Any]]:
    """Persist old, recent and other-tenant records with real String(64) hashes."""
    # Two eligible rows expose partial-batch writes; the other rows protect cutoff and tenant selection.
    async with factory() as session:
        # 调用 session.add_all 完成 _seed_usage 此阶段的边界操作
        session.add_all(
            Enterprise(id=enterprise_id, name=f"Archive {enterprise_id}", code=f"archive-{enterprise_id}")
            for enterprise_id in (7, 8)
        )
        # 逐轮处理 NOW、timedelta，使 _seed_usage 按声明的范围推进
        for record_id, enterprise_id, accounted_at in (
            (41, 7, NOW - timedelta(days=60)),
            (42, 7, NOW - timedelta(days=60)),
            (43, 7, NOW - timedelta(days=1)),
            (44, 8, NOW - timedelta(days=60)),
        ):
            # 为 _seed_usage 准备 record 场景数据
            record = _usage_record()
            # Independent fact/attempt identities keep the production uniqueness constraints active.
            record.id = record_id
            # 为 _seed_usage 准备 record.enterprise_id 场景数据
            record.enterprise_id = enterprise_id
            # 为 _seed_usage 准备 record.fact_key 场景数据
            record.fact_key = f"primary:{record_id}"
            # 为 _seed_usage 准备 record.request_id 场景数据
            record.request_id = f"request-{record_id}"
            # 为 _seed_usage 准备 record.provider_attempt_id 场景数据
            record.provider_attempt_id = record_id + 20
            # 为 _seed_usage 准备 record.provider_scope_key, record.account_scope_key 场景数据
            record.provider_scope_key = record.account_scope_key = f"enterprise:{enterprise_id}"
            # 为 _seed_usage 准备 record.accounted_at 场景数据
            record.accounted_at = accounted_at
            # 为 _seed_usage 准备 record.fact_payload_hash 场景数据
            record.fact_payload_hash = hashlib.sha256(f"usage-fact-{record_id}".encode()).hexdigest()
            # 订阅与按量共用治理快照字段，仅契约内部的价格证据不同。
            if pricing == "subscription":
                # 订阅没有企业原价目录身份，但与按量一样必须保留治理计费快照。
                record.quota_eq_rate_catalog_id = None
                # 为 _seed_usage 准备 record.quota_eq_pricing_rule_id 场景数据
                record.quota_eq_pricing_rule_id = 106
                # 为 _seed_usage 准备 record.governance_pricing_snapshot 场景数据
                record.governance_pricing_snapshot = {
                    "attempt_pricing": {"pricing_rule": {"id": 106, "formula_version": "quota-eq-v1"}}
                }
            # 通过 session.add 维护 _seed_usage 的阶段集合，使后续成员处理基于最新状态
            session.add(record)
        # 提交事务，使本次数据库变更生效
        await session.commit()
    # 将 _snapshots、factory 交还调用方，作为 _seed_usage 的处理结果
    return await _snapshots(factory)


async def _warm() -> int:
    """Run the real warm stage with its production commit/rollback owner."""
    # Retain the production stage boundary rather than replacing transaction handling with a mock.
    return await runtime._run_step(runtime._warm_usage_records, enterprise_id=7, cutoff=CUTOFF, batch_size=10, now=NOW)


async def _assert_warm(factory: async_sessionmaker[AsyncSession], before: dict[int, dict[str, Any]]) -> None:
    """Verify both hash contracts and full original payloads after database reload."""
    # Warm snapshots must retain the complete committed input, with binary archive checksums kept distinct.
    after = await _snapshots(factory)
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as session:
        # 按查询约定提取 archives，让后续逻辑区分空结果和实际记录
        archives = (await session.scalars(select(UsageRecordArchive))).all()
        # 核对 archive.usage_record_id、archives 满足 _assert_warm 的预期契约
        assert {archive.usage_record_id for archive in archives} == {41, 42}
        # 逐轮处理 archives，使 _assert_warm 按声明的范围推进
        for archive in archives:
            # 为 _assert_warm 准备 record_id 场景数据
            record_id = archive.usage_record_id
            # 核对 archive.compressed_payload 满足 _assert_warm 的预期契约
            assert archive.compressed_payload is not None
            # 为 _assert_warm 准备 payload 场景数据
            payload = gzip.decompress(archive.compressed_payload)
            # 核对 before、record_id、json.loads、payload 满足 _assert_warm 的预期契约
            assert json.loads(payload)["record"] == before[record_id]
            # 核对 archive.payload_sha256、hashlib.sha256(…).digest、hashlib.sha256、p… 满足 _assert_warm 的预期契约
            assert archive.payload_sha256 == hashlib.sha256(payload).digest()
            # 核对 isinstance、archive.payload_sha256、bytes 满足 _assert_warm 的预期契约
            assert isinstance(archive.payload_sha256, bytes)
            # 核对 hashlib.sha256(…).hexdigest、hashlib.sha256、payload、after、record_… 满足 _assert_warm 的预期契约
            assert (
                after[record_id]["evidence_snapshot"]["_archive"]["payload_sha256"]
                == hashlib.sha256(payload).hexdigest()
            )
            # The fact hash stays the original string; amounts, tokens and ledger linkage do not change.
            assert isinstance(after[record_id]["fact_payload_hash"], str)
            # 核对 before、record_id、after 满足 _assert_warm 的预期契约
            assert after[record_id]["evidence_snapshot"]["fact_payload_hash"] == before[record_id]["fact_payload_hash"]
            # 核对 key、FACT_FIELDS、after、record_id、before 满足 _assert_warm 的预期契约
            assert {key: after[record_id][key] for key in FACT_FIELDS} == {
                key: before[record_id][key] for key in FACT_FIELDS
            }
            # 核对 after、record_id 满足 _assert_warm 的预期契约
            assert after[record_id]["archive_tier"] == "warm"
            # 核对 after、record_id 满足 _assert_warm 的预期契约
            assert after[record_id]["version"] == 2
    # Neither a recent same-enterprise record nor an old other-enterprise record enters this batch.
    assert after[43] == before[43]
    # 核对 after、before 满足 _assert_warm 的预期契约
    assert after[44] == before[44]


# 两种现行模式都验证冷热层恢复，不再保留旧目录估值兼容分支。
@pytest.mark.parametrize("pricing", ["payg", "subscription"])
async def test_persisted_usage_survives_warm_cold_and_replay(
    archive_db: async_sessionmaker[AsyncSession], tmp_path: Path, pricing: str
) -> None:
    """Preserve original facts across database reloads, both storage tiers and repeated runs."""
    # This starts from actual ORM writes and separate read sessions for both supported pricing paths.
    before = await _seed_usage(archive_db, pricing)
    # 核对 _warm 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
    assert await _warm() == 2
    # 等待 _assert_warm 完成 test_persisted_usage_survives_warm_cold_and_replay 此阶段的边界操作
    await _assert_warm(archive_db, before)
    # 核对 _warm 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
    assert await _warm() == 0
    # Cold export reads the persisted warm payload, writes a real temporary file and verifies it.
    cold_args = dict(enterprise_id=7, cutoff=CUTOFF, batch_size=10, configured_path="tenant-data", now=NOW)
    # 核对 runtime._run_step、runtime._cool_usage_records、cold_args 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
    assert await runtime._run_step(runtime._cool_usage_records, **cold_args) == 2
    # 核对 runtime._run_step、runtime._cool_usage_records、cold_args 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
    assert await runtime._run_step(runtime._cool_usage_records, **cold_args) == 0
    # 为 persisted_usage_survives_warm_cold_and_replay 准备 after 场景数据
    after = await _snapshots(archive_db)
    # 把资源使用限定在 archive_db() 内，退出时交还上下文管理器收尾
    async with archive_db() as session:
        # 为 persisted_usage_survives_warm_cold_and_replay 准备 manifest 场景数据
        manifest = (await session.scalars(select(ArchiveManifest))).one()
        # 按查询约定提取 archives，让后续逻辑区分空结果和实际记录
        archives = (await session.scalars(select(UsageRecordArchive))).all()
        # One verified manifest contains the two original records; retries create no duplicate archives.
        assert manifest.record_count == 2
        # 保存 stored 的本次读取快照，后续校验以同一份输入为准
        stored = (tmp_path / "cold" / manifest.object_key).read_bytes()
        # 为 persisted_usage_survives_warm_cold_and_replay 准备 verified 场景数据
        verified = runtime.verify_cold_payload(
            stored, expected_file_sha256=manifest.file_sha256, expected_content_sha256=manifest.content_sha256
        )
        # 核对 record_id、entry、verified、before 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
        assert {entry["record_id"]: entry["payload"]["record"] for entry in verified} == {
            record_id: before[record_id] for record_id in (41, 42)
        }
        # 核对 archive.usage_record_id、archives 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
        assert {archive.usage_record_id for archive in archives} == {41, 42}
        # 逐轮处理 archives，使 test_persisted_usage_survives_warm_cold_and_replay 按声明的范围推进
        for archive in archives:
            # 为 persisted_usage_survives_warm_cold_and_replay 准备 record_id 场景数据
            record_id = archive.usage_record_id
            # 核对 archive.storage_tier 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
            assert archive.storage_tier == "cold"
            # 核对 archive.compressed_payload 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
            assert archive.compressed_payload is None
            # 核对 archive.manifest_id、manifest.id 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
            assert archive.manifest_id == manifest.id
            # 核对 after、record_id 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
            assert after[record_id]["archive_tier"] == "cold"
            # 核对 after、record_id 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
            assert after[record_id]["version"] == 3
            # 核对 before、record_id、after 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
            assert after[record_id]["evidence_snapshot"]["fact_payload_hash"] == before[record_id]["fact_payload_hash"]
            # 核对 key、FACT_FIELDS、after、record_id、before 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
            assert {key: after[record_id][key] for key in FACT_FIELDS} == {
                key: before[record_id][key] for key in FACT_FIELDS
            }
    # Retention and tenant boundaries remain intact after both transitions.
    assert after[43] == before[43]
    # 核对 after、before 满足 persisted_usage_survives_warm_cold_and_replay 的预期契约
    assert after[44] == before[44]


# 任一模式压缩失败都必须整批回滚，再次执行不能丢失原价格证据。
@pytest.mark.parametrize("pricing", ["payg", "subscription"])
async def test_failed_compaction_rolls_back_entire_batch_then_retries(
    archive_db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch, pricing: str
) -> None:
    """Roll back flushed archive rows and earlier compactions when a later row fails."""
    # Fail only after both rows have been modified, so partial progress would be visible without rollback.
    before = await _seed_usage(archive_db, pricing)
    # 为 failed_compaction_rolls_back_entire_batch_then_retries 准备 compact 场景数据
    compact = runtime._compact_usage_record
    # 为 failed_compaction_rolls_back_entire_batch_then_retries 准备 compacted 场景数据
    compacted: list[int] = []

    def fail_after_second(record: UsageRecord, archive: UsageRecordArchive, *, archived_at: datetime) -> None:
        """Inject a failure after real compaction, inside the production transaction."""
        # Keeping real compaction verifies that rollback restores already changed snapshots and versions.
        compact(record, archive, archived_at=archived_at)
        # 通过 compacted.append 维护 fail_after_second 的阶段集合，使后续成员处理基于最新状态
        compacted.append(record.id)
        # 用 record.id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if record.id == 42:
            # 终止 fail_after_second 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("injected_compaction_failure")

    # 把资源使用限定在 monkeypatch.context() 内，退出时交还上下文管理器收尾
    with monkeypatch.context() as patch:
        # 为 failed_compaction_rolls_back_entire_batch_then_retries 替换此处依赖，使测试输入和外部副作用可控
        patch.setattr(runtime, "_compact_usage_record", fail_after_second)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_compaction_rolls_back_entire_batch_then_retries 通过
        with pytest.raises(RuntimeError, match="injected_compaction_failure"):
            # 等待 _warm 完成 test_failed_compaction_rolls_back_entire_batch_then_retries 此阶段的边界操作
            await _warm()
    # Fresh sessions must see neither archive inserts nor a half-compacted first record.
    assert compacted == [41, 42]
    # 核对 before、_snapshots、archive_db 满足 failed_compaction_rolls_back_entire_batch_then_retries 的预期契约
    assert await _snapshots(archive_db) == before
    # 把资源使用限定在 archive_db() 内，退出时交还上下文管理器收尾
    async with archive_db() as session:
        # 核对 Await.all、session.scalars、select、UsageRecordArchive 满足 failed_compaction_rolls_back_entire_batch_then_retr…
        assert (await session.scalars(select(UsageRecordArchive))).all() == []
    # Removing the fault allows a single successful batch and a harmless repeated run.
    assert await _warm() == 2
    # 等待 _assert_warm 完成 test_failed_compaction_rolls_back_entire_batch_then_retries 此阶段的边界操作
    await _assert_warm(archive_db, before)
    # 核对 _warm 满足 failed_compaction_rolls_back_entire_batch_then_retries 的预期契约
    assert await _warm() == 0
