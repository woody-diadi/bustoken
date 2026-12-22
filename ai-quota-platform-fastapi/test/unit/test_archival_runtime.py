"""Contracts for the V2 hot/warm/cold archival pipeline."""

# 模块说明：实现 test_archival_runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 test_archival_runtime 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 test_archival_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 gzip 依赖，使 test_archival_runtime 使用标准接口完成其职责
import gzip

# 装配 hashlib 依赖，使 test_archival_runtime 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_archival_runtime 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_archival_runtime 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_archival_runtime 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import get_jobs

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用真实实现 app.domains.archival，避免在本模块复制其规则
from app.domains.archival import runtime as archival_runtime

# 复用真实实现 app.domains.archival.models，避免在本模块复制其规则
from app.domains.archival.models import ArchiveManifest, UsageRecordArchive

# 复用真实实现 app.domains.archival.policy，避免在本模块复制其规则
from app.domains.archival.policy import ArchivePolicy

# 复用真实实现 app.domains.archival.runtime，避免在本模块复制其规则
from app.domains.archival.runtime import (
    _compact_usage_record,
    _write_cold_batch,
    resolve_cold_directory,
    serialize_model_payload,
    verify_cold_payload,
)

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.platform.api.audit，避免在本模块复制其规则
from app.domains.platform.api.audit import _projection as audit_projection

# 复用真实实现 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用真实实现 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import _latest_audit_hash

# 复用真实实现 app.main，避免在本模块复制其规则
from app.main import lifespan

# 复用真实实现 tools.archive_tool，避免在本模块复制其规则
from tools.archive_tool import _write_private_text


# 业务意图：为测试场景构造 方法 _usage_record 所需的输入、状态或替身。
def _usage_record() -> UsageRecord:
    """为测试场景构造 方法 _usage_record 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UsageRecord(
        id=41,
        enterprise_id=7,
        request_id="request-41",
        provider_attempt_id=61,
        accounting_kind="usage",
        # 事实摘要在生产模型中是 String(64)，夹具也必须使用已经编码的十六进制文本。
        fact_payload_hash=hashlib.sha256(b"usage-fact-41").hexdigest(),
        fact_key="primary",
        user_id=9,
        user_primary_department_id=3,
        access_key_id=12,
        accounting_scope="department",
        department_id=3,
        provider_id=5,
        provider_scope_key="enterprise:7",
        provider_account_id=6,
        account_scope_key="enterprise:7",
        client_type="openai",
        scope_snapshot={
            "department": {"id": 3, "name": "研发"},
            "quota_account_id": 105,
        },
        routing_snapshot={
            "pool_id": "account_pool:12",
            "route": ["primary", "fallback"],
        },
        requested_model_raw="gpt-4.1",
        requested_collection_id=101,
        served_collection_id=101,
        collection_version=1,
        target_pool_id=12,
        route_target_id="primary",
        account_model_binding_id=41,
        remote_model_id="upstream-gpt",
        valuation_model_id=101,
        normalized_service_tier="standard",
        collection_alias_id=103,
        quota_eq_rate_catalog_id=104,
        stream=False,
        request_count=1,
        input_tokens=10,
        output_tokens=20,
        cache_read_tokens=0,
        cache_creation_tokens=0,
        reasoning_tokens=0,
        additional_usage={"vendor": {"cached": False}},
        usage_quality="exact",
        evidence_mode="response_usage",
        evidence_snapshot={
            "accounting_fingerprint": "fingerprint-41",
            "internal_quota_tokens": "30",
            "response_headers": {"request-id": "upstream-41"},
        },
        quota_eq_amount=Decimal("0.50"),
        # 归档夹具只保留统一治理价格证据，历史目录 ID 属于快照内容而非旧字段。
        quota_eq_pricing_rule_id=106,
        governance_pricing_snapshot={"catalog_id": 104, "pricing_rule_id": 106, "rates": ["input", "output"]},
        raw_usage_snapshot={"input_tokens": 10, "output_tokens": 20},
        normalized_quantity_snapshot={"input_tokens": 10, "output_tokens": 20},
        usage_normalization_version="usage-normalization-v1",
        valuation_formula_version="quota-eq-v1",
        quota_reservation_id=105,
        accounted_at=datetime(2025, 1, 1, 12, 0),
        archive_tier="hot",
        archived_at=None,
        version=1,
    )


# 业务意图：验证 方法 test_usage_warm_archive_preserves_full_payload_and_compacts_index 覆盖的业务场景、约束条件和异常边界。
def test_usage_warm_archive_preserves_full_payload_and_compacts_index() -> None:
    """验证 方法 test_usage_warm_archive_preserves_full_payload_and_compacts_index 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _usage_record 获取 record，供后续业务分支继续处理。
    record = _usage_record()
    # 调用 serialize_model_payload 获取 payload，供后续业务分支继续处理。
    payload = serialize_model_payload(record, record_type="usage_record")
    # 调用 UsageRecordArchive 获取 archive，供后续业务分支继续处理。
    archive = UsageRecordArchive(
        id=81,
        enterprise_id=record.enterprise_id,
        usage_record_id=record.id,
        source_accounted_at=record.accounted_at,
        archive_schema_version=2,
        payload_sha256=hashlib.sha256(payload).digest(),
        payload_bytes=len(payload),
        stored_bytes=len(gzip.compress(payload)),
        compressed_payload=gzip.compress(payload),
        storage_tier="warm",
    )

    # 调用 _compact_usage_record 完成当前阶段的外部交互或状态处理。
    _compact_usage_record(
        record,
        archive,
        archived_at=datetime(2026, 7, 29, 12, 0),
    )

    # 调用 loads 获取 archived，供后续业务分支继续处理。
    archived = json.loads(payload)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert archived["record"]["routing_snapshot"]["route"] == [
        "primary",
        "fallback",
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.archive_tier == "warm"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.routing_snapshot["_archive"]["archive_id"] == 81
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.routing_snapshot["pool_id"] == "account_pool:12"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "route" not in record.routing_snapshot
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.scope_snapshot["quota_account_id"] == 105
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.additional_usage == {"vendor": {"cached": False}}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.evidence_snapshot["accounting_fingerprint"] == "fingerprint-41"
    # 归档前后保留同一个事实哈希，不能把十六进制文本再次编码成另一个摘要。
    assert record.evidence_snapshot["fact_payload_hash"] == hashlib.sha256(b"usage-fact-41").hexdigest()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "response_headers" not in record.evidence_snapshot
    # 保证内部不变量成立，避免无效状态继续传播。
    # 热层压缩后的治理快照必须带归档定位，才能恢复完整审计证据。
    assert record.governance_pricing_snapshot["_archive"]["archive_id"] == 81
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.version == 2


# 业务意图：验证 方法 test_cold_batch_is_deterministic_and_verified 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cold_batch_is_deterministic_and_verified(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_cold_batch_is_deterministic_and_verified 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", str(tmp_path))
    # 调用 datetime 获取 source_at，供后续业务分支继续处理。
    source_at = datetime(2025, 1, 1, 12, 0)
    # 准备 payloads，作为当前流程的中间状态或输出数据。
    payloads = [
        json.dumps(
            {
                "archive_schema_version": 1,
                "record_type": "usage_record",
                "record": {"id": record_id},
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        for record_id in (1, 2)
    ]
    # 准备 entries，作为当前流程的中间状态或输出数据。
    entries = [
        (
            index,
            source_at,
            payload,
            hashlib.sha256(payload).digest(),
        )
        for index, payload in enumerate(payloads, start=1)
    ]

    # 调用 _write_cold_batch 获取 (first, first_key)，供后续业务分支继续处理。
    first, first_key = await _write_cold_batch(
        record_type="usage_record",
        enterprise_id=7,
        configured_path="customer-archive",
        entries=entries,
    )
    # 调用 _write_cold_batch 获取 (second, second_key)，供后续业务分支继续处理。
    second, second_key = await _write_cold_batch(
        record_type="usage_record",
        enterprise_id=7,
        configured_path="customer-archive",
        entries=entries,
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.id == second.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first_key == second_key
    # 调用 read_bytes 获取 stored，供后续业务分支继续处理。
    stored = (tmp_path / first_key).read_bytes()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert stored[9] == 255  # Platform-neutral gzip header.
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.file_sha256 == hashlib.sha256(stored).digest()
    # 调用 verify_cold_payload 获取 verified，供后续业务分支继续处理。
    verified = verify_cold_payload(
        stored,
        expected_file_sha256=first.file_sha256,
        expected_content_sha256=first.content_sha256,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(verified) == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.record_count == 2

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="archive_file_checksum_invalid"):
        # 调用 verify_cold_payload 完成当前阶段的外部交互或状态处理。
        verify_cold_payload(
            stored + b"corrupt",
            expected_file_sha256=first.file_sha256,
        )

    # 准备 mismatched_payload，作为当前流程的中间状态或输出数据。
    mismatched_payload = payloads[0]
    # 准备 mismatched_envelope，作为当前流程的中间状态或输出数据。
    mismatched_envelope = (
        json.dumps(
            {
                "payload": json.loads(mismatched_payload),
                "payload_sha256": hashlib.sha256(mismatched_payload).hexdigest(),
                "record_id": 99,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="archive_record_identity_mismatch"):
        # 调用 verify_cold_payload 完成当前阶段的外部交互或状态处理。
        verify_cold_payload(gzip.compress(mismatched_envelope, mtime=0))


# 业务意图：验证 方法 test_cold_directory_cannot_escape_global_root 覆盖的业务场景、约束条件和异常边界。
def test_cold_directory_cannot_escape_global_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_cold_directory_cannot_escape_global_root 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", str(tmp_path / "allowed"))

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(
        ValueError,
        match="archive_path_outside_allowed_root",
    ):
        # 调用 resolve_cold_directory 完成当前阶段的外部交互或状态处理。
        resolve_cold_directory(
            str(tmp_path / "outside"),
            enterprise_id=7,
        )


# 默认目录与自定义目录都必须阻止把冷归档根放到公开文件树中。
@pytest.mark.parametrize("upload_dir", ["uploads", "public-files"])
def test_cold_directory_cannot_use_public_uploads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    upload_dir: str,
) -> None:
    """验证冷归档根使用配置的公开上传目录时会被拒绝。"""
    # 混用绝对上传路径和相对归档路径，验证归一化后仍能识别公开目录。
    monkeypatch.chdir(tmp_path)
    # 为 cold_directory_cannot_use_public_uploads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / upload_dir))
    # 为 cold_directory_cannot_use_public_uploads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", f"{upload_dir}/archive")

    # 即使企业子目录合法，也不能绕过全局冷归档根的公开目录限制。
    with pytest.raises(ValueError, match="archive_root_public_directory_forbidden"):
        # 调用 resolve_cold_directory 完成 test_cold_directory_cannot_use_public_uploads 此阶段的边界操作
        resolve_cold_directory("tenant-data", enterprise_id=7)


# 全局归档根合法时，企业子目录也必须避开配置的公开上传目录。
@pytest.mark.parametrize("upload_dir", ["uploads", "public-files"])
def test_cold_directory_child_cannot_use_public_uploads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    upload_dir: str,
) -> None:
    """验证企业归档子目录不能落在默认或自定义公开上传目录内。"""
    # 公开目录位于允许根之内，确保命中公开目录限制而非根路径越界检查。
    monkeypatch.chdir(tmp_path)
    # 为 cold_directory_child_cannot_use_public_uploads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    # 为 cold_directory_child_cannot_use_public_uploads 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", str(tmp_path))

    # 相对企业路径最终进入公开文件树时，拒绝生成可被 HTTP 下载的归档。
    with pytest.raises(ValueError, match="archive_path_public_directory_forbidden"):
        # 调用 resolve_cold_directory 完成 test_cold_directory_child_cannot_use_public_uploads 此阶段的边界操作
        resolve_cold_directory(f"{upload_dir}/archive", enterprise_id=7)


# 业务意图：验证 方法 test_archive_policy_requires_ordered_storage_tiers 覆盖的业务场景、约束条件和异常边界。
def test_archive_policy_requires_ordered_storage_tiers() -> None:
    """验证 方法 test_archive_policy_requires_ordered_storage_tiers 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 from_config 获取 policy，供后续业务分支继续处理。
    policy = ArchivePolicy.from_config({})
    # 调用 validate 完成当前阶段的外部交互或状态处理。
    policy.validate()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.enabled is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.usage_hot_days == 30
    # 保证内部不变量成立，避免无效状态继续传播。
    assert policy.usage_warm_days == 180

    # 调用 from_config 获取 legacy_policy，供后续业务分支继续处理。
    legacy_policy = ArchivePolicy.from_config(
        {
            "usage_log_retention_days": 365,
            "audit_log_hot_retention_days": 730,
        }
    )
    # 调用 validate 完成当前阶段的外部交互或状态处理。
    legacy_policy.validate()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert legacy_policy.usage_warm_days == 366
    # 保证内部不变量成立，避免无效状态继续传播。
    assert legacy_policy.audit_warm_days == 731

    # 调用 ArchivePolicy 获取 invalid，供后续业务分支继续处理。
    invalid = ArchivePolicy(
        enabled=True,
        usage_hot_days=90,
        usage_warm_days=30,
        audit_hot_days=90,
        audit_warm_days=365,
        cold_export_path="",
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(
        ValueError,
        match="usage_storage_tier_order_invalid",
    ):
        # 调用 validate 完成当前阶段的外部交互或状态处理。
        invalid.validate()

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(
        ValueError,
        match="usage_log_retention_days_invalid",
    ):
        # 调用 from_config 完成当前阶段的外部交互或状态处理。
        ArchivePolicy.from_config({"usage_log_retention_days": None})


# 业务意图：验证 方法 test_archive_extract_output_requires_explicit_overwrite 覆盖的业务场景、约束条件和异常边界。
def test_archive_extract_output_requires_explicit_overwrite(tmp_path: Path) -> None:
    """验证 方法 test_archive_extract_output_requires_explicit_overwrite 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 output，作为当前流程的中间状态或输出数据。
    output = tmp_path / "recovered.json"
    # 调用 _write_private_text 完成当前阶段的外部交互或状态处理。
    _write_private_text(output, '{"version":1}\n', force=False)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(SystemExit, match="pass --force"):
        # 调用 _write_private_text 完成当前阶段的外部交互或状态处理。
        _write_private_text(output, '{"version":2}\n', force=False)

    # 调用 _write_private_text 完成当前阶段的外部交互或状态处理。
    _write_private_text(output, '{"version":2}\n', force=True)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert output.read_text(encoding="utf-8") == '{"version":2}\n'


# 业务意图：验证 方法 test_archive_worker_is_scheduled_outside_application_lifespan 覆盖的业务场景、约束条件和异常边界。
def test_archive_worker_is_scheduled_outside_application_lifespan() -> None:
    """验证 方法 test_archive_worker_is_scheduled_outside_application_lifespan 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = lifespan.__wrapped__.__code__
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "archive_lifecycle_loop" not in source.co_names
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "archive-lifecycle" in {schedule.name for schedule in get_jobs(settings)}


# 业务意图：验证 方法 test_audit_query_exposes_hot_warm_cold_location_metadata 覆盖的业务场景、约束条件和异常边界。
def test_audit_query_exposes_hot_warm_cold_location_metadata() -> None:
    """验证 方法 test_audit_query_exposes_hot_warm_cold_location_metadata 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 audit_projection 获取 active，供后续业务分支继续处理。
    active = audit_projection(AuditLog, [], archived=False)
    # 调用 audit_projection 获取 archived，供后续业务分支继续处理。
    archived = audit_projection(AuditLogArchive, [], archived=True)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert "storage_tier" in active.selected_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "manifest_id" in active.selected_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "storage_tier" in archived.selected_columns
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "manifest_id" in archived.selected_columns


# 业务意图：验证 方法 test_enterprise_archive_pass_moves_both_domains_to_cold_storage 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_enterprise_archive_pass_moves_both_domains_to_cold_storage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 方法 test_enterprise_archive_pass_moves_both_domains_to_cold_storage 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'archive-test.sqlite'}")

    # 业务意图：为测试场景构造 方法 register_sqlite_functions 所需的输入、状态或替身。
    @event.listens_for(engine.sync_engine, "connect")
    def register_sqlite_functions(connection, _record) -> None:
        """为测试场景构造 方法 register_sqlite_functions 所需的输入、状态或替身。"""
        # 调用 create_function 完成当前阶段的外部交互或状态处理。
        connection.create_function(
            "CHAR_LENGTH",
            1,
            lambda value: len(value) if value is not None else None,
            deterministic=True,
        )
        # 调用 create_function 完成当前阶段的外部交互或状态处理。
        connection.create_function(
            "GREATEST",
            -1,
            lambda *values: max(values),
            deterministic=True,
        )

    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(archival_runtime, "async_session", factory)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", str(tmp_path / "cold"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "ARCHIVE_BATCH_SIZE", 50)

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with engine.begin() as connection:
        # 调用 run_sync 完成当前阶段的外部交互或状态处理。
        await connection.run_sync(Base.metadata.create_all)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as session:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(
            Enterprise(
                id=7,
                name="归档测试企业",
                code="archive-test",
                is_active=True,
                config={
                    "archive_enabled": True,
                    "usage_log_retention_days": 7,
                    "usage_log_warm_retention_days": 8,
                    "audit_log_hot_retention_days": 7,
                    "audit_log_warm_retention_days": 8,
                    "cold_data_export_path": "tenant-data",
                },
            )
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(_usage_record())
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(
            AuditLog(
                id=52,
                enterprise_id=7,
                action="update",
                target_type="config",
                target_id=9,
                detail={"before": "hot", "after": "cold"},
                action_detail="更新归档策略",
                is_privileged=True,
                log_hash="audit-hash-52",
                created_at=datetime(2025, 1, 1, 12, 0),
            )
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()

    # 调用 run_archive_for_enterprise 获取 result，供后续业务分支继续处理。
    result = await archival_runtime.run_archive_for_enterprise(
        7,
        now=datetime(2026, 7, 29, 12, 0),
    )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.usage_warmed == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.usage_cooled == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.audit_warmed == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.audit_cooled == 1
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with factory() as session:
        # 调用 get 获取 usage，供后续业务分支继续处理。
        usage = await session.get(UsageRecord, 41)
        # 调用 scalar 获取 usage_archive，供后续业务分支继续处理。
        usage_archive = await session.scalar(select(UsageRecordArchive).where(UsageRecordArchive.usage_record_id == 41))
        # 调用 get 获取 audit_active，供后续业务分支继续处理。
        audit_active = await session.get(AuditLog, 52)
        # 调用 get 获取 audit_archive，供后续业务分支继续处理。
        audit_archive = await session.get(AuditLogArchive, 52)
        # 调用 all 获取 manifests，供后续业务分支继续处理。
        manifests = (
            (await session.execute(select(ArchiveManifest).order_by(ArchiveManifest.record_type))).scalars().all()
        )
        # 调用 _latest_audit_hash 获取 latest_audit_hash，供后续业务分支继续处理。
        latest_audit_hash = await _latest_audit_hash(
            session,
            enterprise_id=7,
            exclude_id=999,
        )

    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage.archive_tier == "cold"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage.routing_snapshot["_archive"]["archive_id"] == usage_archive.id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage.routing_snapshot["_archive"]["storage_tier"] == "cold"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage.routing_snapshot["_archive"]["manifest_id"] == usage_archive.manifest_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage.version == 3
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage_archive.storage_tier == "cold"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert usage_archive.compressed_payload is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_active is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_archive.storage_tier == "cold"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_archive.detail is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert latest_audit_hash == "audit-hash-52"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(manifests) == 2
    # 遍历 manifests，逐项执行当前集合的处理逻辑。
    for manifest in manifests:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (tmp_path / "cold" / manifest.object_key).is_file()

    # 调用 dispose 完成当前阶段的外部交互或状态处理。
    await engine.dispose()
