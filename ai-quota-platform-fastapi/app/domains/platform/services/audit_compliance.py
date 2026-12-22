"""Audit compliance summaries, cross-tier integrity checks, and report jobs.

审计合规：跨热/温/冷层校验哈希链，并异步生成合规报表。
调用方：app.domains.platform.api.audit_compliance 创建校验任务与报表；
background_runtime.run_audit_compliance_jobs_pass 定时领取 queued 任务。
校验只读审计事实，不改 log_hash。报表文件写在 AUDIT_COMPLIANCE_REPORT_ROOT，
默认保留 AUDIT_COMPLIANCE_REPORT_TTL_DAYS 天。
"""

# 模块说明：实现 audit_compliance 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 audit_compliance 使用标准接口完成其职责
import asyncio

# 装配 bisect_right 依赖，使 audit_compliance 使用标准接口完成其职责
from bisect import bisect_right
from collections import Counter, deque

# 装配 Iterable 依赖，使 audit_compliance 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 csv 依赖，使 audit_compliance 使用标准接口完成其职责
import csv

# 装配 dataclass 依赖，使 audit_compliance 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta, tzinfo 依赖，使 audit_compliance 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta, tzinfo

# 装配 hashlib 依赖，使 audit_compliance 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 audit_compliance 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 audit_compliance 使用标准接口完成其职责
from pathlib import Path

# 装配 Any, overload 依赖，使 audit_compliance 使用标准接口完成其职责
from typing import Any, overload

# 装配 uuid4 依赖，使 audit_compliance 使用标准接口完成其职责
from uuid import uuid4

# 装配 ZoneInfo, ZoneInfoNotFoundError 依赖，使 audit_compliance 使用标准接口完成其职责
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import load_only

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope, log_item_result

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.domains.archival.models，避免在本模块复制其规则
from app.domains.archival.models import ArchiveManifest

# 复用共享边界 app.domains.archival.runtime，避免在本模块复制其规则
from app.domains.archival.runtime import verify_cold_payload

# 复用共享边界 app.domains.platform.models.audit_compliance，避免在本模块复制其规则
from app.domains.platform.models.audit_compliance import (
    AuditComplianceReportJob,
    AuditIntegrityVerificationRun,
)

# 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用共享边界 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.utils.bulk，避免在本模块复制其规则
from app.utils.bulk import bounded_work, check_query_budget, input_budget, query_pages

# 复用共享边界 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import atomic_text_output, file_sha256, read_file_bounded

# 复用共享边界 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import (
    AUDIT_HASH_CANONICALIZATION_VERSION,
    AUDIT_RECORD_FIELDS,
    verify_log_hash,
)

# 复用共享边界 app.utils.masking，避免在本模块复制其规则
from app.utils.masking import mask_sensitive_fields
from app.utils.record_export import spreadsheet_row

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as utc_now


# 准备 _AUDIT_FIELDS，作为当前流程的中间状态或输出数据。
_AUDIT_FIELDS = AUDIT_RECORD_FIELDS


# 业务意图：Structured compliance-domain failure.
class AuditComplianceError(RuntimeError):
    """Structured compliance-domain failure.

    带 code 与 HTTP 状态的合规域错误，供 API 原样返回。
    """

    # 业务意图：保存错误码、消息与 HTTP 状态码。
    def __init__(self, code: str, message: str, *, status_code: int = 400):
        """保存错误码、消息与 HTTP 状态码。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message)
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code


# 业务意图：跨存储层的一条审计记录视图。
@dataclass(frozen=True)
class AuditEntry:
    """跨存储层的一条审计记录视图。

    storage_tier 为 hot / warm / cold；cold 才带 manifest_id。
    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 storage_tier，作为当前流程的中间状态或输出数据。
    storage_tier: str
    # 准备 data，作为当前流程的中间状态或输出数据。
    data: dict[str, Any]
    # 准备 manifest_id，作为当前流程的中间状态或输出数据。
    manifest_id: str | None = None


# 业务意图：写入 DATETIME 列前去掉时区，保持与库内 naive UTC 一致。
# 非空输入保持非空返回；可空输入保留原有空值语义。
@overload
def _db_time(value: datetime) -> datetime: ...


# 定义函数 _db_time，接收 value
@overload
def _db_time(value: None) -> None: ...


def _db_time(value: datetime | None) -> datetime | None:
    """写入 DATETIME 列前去掉时区，保持与库内 naive UTC 一致。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 value.tzinfo is None 选择对应业务分支。
    if value.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：把字符串或 naive datetime 规范成 UTC aware，便于跨层比较。
# 非空输入保持非空返回；可空输入保留原有空值语义。
@overload
def _as_utc(value: datetime | str) -> datetime: ...


# 定义函数 _as_utc，接收 value
@overload
def _as_utc(value: None) -> None: ...


def _as_utc(value: datetime | str | None) -> datetime | None:
    """把字符串或 naive datetime 规范成 UTC aware，便于跨层比较。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 根据 isinstance(value, str) 选择对应业务分支。
    if isinstance(value, str):
        # 调用 fromisoformat 获取 value，供后续业务分支继续处理。
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：对任务载荷做稳定 JSON 后算 SHA-256，用于幂等冲突检测。
def _canonical_hash(value: dict[str, Any]) -> str:
    """对任务载荷做稳定 JSON 后算 SHA-256，用于幂等冲突检测。"""
    # 调用 encode 获取 encoded，供后续业务分支继续处理。
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(encoded).hexdigest()


# 业务意图：企业链按 enterprise_id 过滤；None 表示系统链（enterprise_id IS NULL）。
def _scope_predicate(model, enterprise_id: int | None):
    """企业链按 enterprise_id 过滤；None 表示系统链（enterprise_id IS NULL）。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return model.enterprise_id.is_(None) if enterprise_id is None else model.enterprise_id == enterprise_id


# 业务意图：按 created_at 生成半开区间谓词：[start_at, end_at)。
def _range_predicates(model, start_at: datetime | None, end_at: datetime | None) -> list[Any]:
    """按 created_at 生成半开区间谓词：[start_at, end_at)。"""
    # 准备 predicates，作为当前流程的中间状态或输出数据。
    predicates: list[Any] = []
    # 根据 start_at is not None 选择对应业务分支。
    if start_at is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        predicates.append(model.created_at >= _db_time(start_at))
    # 根据 end_at is not None 选择对应业务分支。
    if end_at is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        predicates.append(model.created_at < _db_time(end_at))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return predicates


# 业务意图：抽取参与哈希与导出的审计字段，字段集见 _AUDIT_FIELDS。
def _model_data(row: Any) -> dict[str, Any]:
    """抽取参与哈希与导出的审计字段，字段集见 _AUDIT_FIELDS。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {field: getattr(row, field) for field in _AUDIT_FIELDS}


# 业务意图：把冷归档 object_key 限制在 ARCHIVE_COLD_ROOT 内，防止路径穿越。
def _safe_archive_path(object_key: str) -> Path:
    """把冷归档 object_key 限制在 ARCHIVE_COLD_ROOT 内，防止路径穿越。"""
    # 调用 resolve 获取 root，供后续业务分支继续处理。
    root = Path(settings.ARCHIVE_COLD_ROOT).resolve()
    # 调用 resolve 获取 path，供后续业务分支继续处理。
    path = (root / object_key).resolve()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 relative_to 完成当前阶段的外部交互或状态处理。
        path.relative_to(root)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_object_path_invalid") from exc
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 业务意图：按清单从冷存储回灌归档记录，并收集完整性错误。
async def _hydrate_cold_rows(
    db: AsyncSession,
    rows: Iterable[AuditLogArchive],
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]]]:
    """按清单从冷存储回灌归档记录，并收集完整性错误。

    会核对清单范围、object_key 哈希、文件/内容摘要以及每条 payload_sha256。
    读失败记入 errors，不中断其它清单。
    """
    # 调用 list 获取 selected，供后续业务分支继续处理。
    selected = list(rows)
    # 根据 not selected 选择对应业务分支。
    if not selected:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}, []
    # 准备 by_manifest，作为当前流程的中间状态或输出数据。
    by_manifest: dict[str, list[AuditLogArchive]] = {}
    # 准备 errors，作为当前流程的中间状态或输出数据。
    errors: list[dict[str, Any]] = []
    # 遍历 selected，逐项执行当前集合的处理逻辑。
    for row in selected:
        # 根据 not row.manifest_id 选择对应业务分支。
        if not row.manifest_id:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append({"error": "manifest_missing", "log_id": row.id})
            # 根据当前条件调整循环控制流。
            continue
        # 调用 append 完成当前阶段的外部交互或状态处理。
        by_manifest.setdefault(row.manifest_id, []).append(row)

    # 准备 hydrated，作为当前流程的中间状态或输出数据。
    hydrated: dict[int, dict[str, Any]] = {}
    # 遍历 by_manifest.items()，逐项执行当前集合的处理逻辑。
    for manifest_id, manifest_rows in by_manifest.items():
        # 调用 get 获取 manifest，供后续业务分支继续处理。
        manifest = await db.get(ArchiveManifest, manifest_id)
        # 根据 manifest is None or manifest.record_type != 'audit_log' 选择对应业务分支。
        if manifest is None or manifest.record_type != "audit_log":
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append({"error": "manifest_missing", "manifest_id": manifest_id})
            # 根据当前条件调整循环控制流。
            continue
        # 准备 expected_enterprise，作为当前流程的中间状态或输出数据。
        expected_enterprise = manifest_rows[0].enterprise_id
        # 根据 manifest.enterprise_id != expected_enterprise 选择对应业务分支。
        if manifest.enterprise_id != expected_enterprise:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append({"error": "manifest_scope_mismatch", "manifest_id": manifest_id})
            # 根据当前条件调整循环控制流。
            continue
        # object_key 与其哈希不一致说明清单本身被改过。
        if hashlib.sha256(manifest.object_key.encode("utf-8")).digest() != manifest.object_key_hash:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append({"error": "manifest_object_key_mismatch", "manifest_id": manifest_id})
            # 根据当前条件调整循环控制流。
            continue
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 冷文件 I/O 放到线程，避免阻塞事件循环。
            stored = await asyncio.to_thread(
                read_file_bounded,
                _safe_archive_path(manifest.object_key),
                max_bytes=settings.ARCHIVE_MAX_CONTENT_BYTES,
            )
            # 调用 verify_cold_payload 获取 envelopes，供后续业务分支继续处理。
            envelopes = verify_cold_payload(
                stored,
                expected_file_sha256=manifest.file_sha256,
                expected_content_sha256=manifest.content_sha256,
            )
            # 根据 len(envelopes) != manifest.record_count 选择对应业务分支。
            if len(envelopes) != manifest.record_count:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("archive_manifest_record_count_mismatch")
            # 准备 ids，作为当前流程的中间状态或输出数据。
            ids = [int(item["record_id"]) for item in envelopes]
            # 根据 min(ids) != manifest.first_record_id or max(ids) != manifest.last_record_id 选择对应业务分支。
            if min(ids) != manifest.first_record_id or max(ids) != manifest.last_record_id:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("archive_manifest_range_mismatch")
            # 准备 envelope_map，作为当前流程的中间状态或输出数据。
            envelope_map = {int(item["record_id"]): item for item in envelopes}
            # 遍历 manifest_rows，逐项执行当前集合的处理逻辑。
            for row in manifest_rows:
                # 调用 get 获取 envelope，供后续业务分支继续处理。
                envelope = envelope_map.get(row.id)
                # 根据 envelope is None 选择对应业务分支。
                if envelope is None:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    errors.append({"error": "archive_record_missing", "manifest_id": manifest_id, "log_id": row.id})
                    # 根据当前条件调整循环控制流。
                    continue
                # 调用 fromhex 获取 digest，供后续业务分支继续处理。
                digest = bytes.fromhex(envelope["payload_sha256"])
                # 根据 digest != row.payload_sha256 选择对应业务分支。
                if digest != row.payload_sha256:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    errors.append(
                        {"error": "archive_record_digest_mismatch", "manifest_id": manifest_id, "log_id": row.id}
                    )
                    # 根据当前条件调整循环控制流。
                    continue
                # 准备 hydrated[row.id]，作为当前流程的中间状态或输出数据。
                hydrated[row.id] = envelope["payload"]["record"]
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except OSError as exc:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(
                {
                    "error": "archive_read_error",
                    "manifest_id": manifest_id,
                    "reason": str(exc)[:256],
                }
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ApiBoundaryError:
            # Resource refusal cannot be reported as a broken audit hash.
            raise
        # 捕获此处列出的异常，按该分支的规则处理失败
        except (RuntimeError, ValueError) as exc:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(
                {
                    "error": "archive_integrity_error",
                    "manifest_id": manifest_id,
                    "reason": str(exc)[:256],
                }
            )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hydrated, errors


# 业务意图：Read one explicit system/enterprise chain across hot, warm, and cold tiers.
@bounded_work
async def load_audit_entries(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    include_archived: bool,
    platform_scope: bool = False,
) -> tuple[list[AuditEntry], list[dict[str, Any]]]:
    """Read a checked complete chain; reject excess input before loading audit payloads."""
    # Count both tiers before decoding any row; the cap covers the combined chain.
    plans: list[tuple[Any, Any, int]] = []
    # 保存 remaining 的阶段状态，供 load_audit_entries 后续判断与输出复用
    remaining = settings.AUDIT_COMPLIANCE_MAX_REPORT_ROWS
    # 经 input_budget 取得 meter，供 load_audit_entries 后续步骤使用
    meter = input_budget()
    # 保存 models 的阶段状态，供 load_audit_entries 后续判断与输出复用
    models = [AuditLog, AuditLogArchive] if include_archived else [AuditLog]
    # 逐轮处理 models，使 load_audit_entries 按声明的范围推进
    for model in models:
        # 保存 scope 的阶段状态，供 load_audit_entries 后续判断与输出复用
        scope = [] if platform_scope else [_scope_predicate(model, enterprise_id)]
        # 经 select(…).where 取得 statement，供 load_audit_entries 后续步骤使用
        statement = select(model).where(*scope, *_range_predicates(model, start_at, end_at))
        # 异步调用完成后保留 total，供 load_audit_entries 后续步骤使用
        total = await check_query_budget(
            db,
            statement,
            max_rows=remaining,
            error_code="AUDIT_REPORT_TOO_LARGE",
            budget=meter,
        )
        # 推进 remaining 的累计状态，让后续判定包含本轮处理结果
        remaining -= total
        # 通过 plans.append 维护 load_audit_entries 的阶段集合，使后续成员处理基于最新状态
        plans.append((model, statement, total))
    # Hydrate one archive page at a time, sharing the overall input budget.
    entries: list[AuditEntry] = []
    # 为 load_audit_entries 固定 errors 的成员与顺序，后续处理以此集合为边界
    errors: list[dict[str, Any]] = []
    # 逐轮处理 plans，使 load_audit_entries 按声明的范围推进
    for model, statement, total in plans:
        # 逐轮处理 query_pages、db、statement、total、model.created_at，使 load_audit_entries 按声明的范围推进
        async for page in query_pages(db, statement, keys=[model.created_at, model.id], total=total):
            # 异步调用完成后保留 (hydrated, page_errors)，供 load_audit_entries 后续步骤使用
            hydrated, page_errors = await _hydrate_cold_rows(
                db,
                [row for row in page if model is AuditLogArchive and row.storage_tier == "cold"],
            )
            # 通过 errors.extend 维护 load_audit_entries 的阶段集合，使后续成员处理基于最新状态
            errors.extend(page_errors)
            # 逐轮处理 page，使 load_audit_entries 按声明的范围推进
            for row in page:
                # 保存 tier 的阶段状态，供 load_audit_entries 后续判断与输出复用
                tier = "hot" if model is AuditLog else row.storage_tier
                # 保存 data 的阶段状态，供 load_audit_entries 后续判断与输出复用
                data = hydrated.get(row.id) if tier == "cold" else _model_data(row)
                # 依据 data 区分处理路径，保证 load_audit_entries 只执行适用分支
                if data is not None:
                    # 通过 entries.append 维护 load_audit_entries 的阶段集合，使后续成员处理基于最新状态
                    entries.append(AuditEntry(row.id, tier, data, getattr(row, "manifest_id", None)))
                # Detach only these read rows, never the pending job or caller's writes.
                db.expunge(row)
    # 调用 entries.sort 完成 load_audit_entries 此阶段的边界操作
    entries.sort(key=lambda item: (_as_utc(item.data["created_at"]), item.id))
    # 将 entries、errors 交还调用方，作为 load_audit_entries 的处理结果
    return entries, errors


# 业务意图：取时间边界外侧最近的一条记录，作为区间校验的前驱或后继锚点。
async def _edge_entry(
    db: AsyncSession,
    *,
    enterprise_id: int | None,
    boundary: datetime,
    before: bool,
    include_archived: bool,
) -> tuple[AuditEntry | None, list[dict[str, Any]]]:
    """取时间边界外侧最近的一条记录，作为区间校验的前驱或后继锚点。"""
    # 准备 candidates，作为当前流程的中间状态或输出数据。
    candidates: list[Any] = []
    # 准备 models，作为当前流程的中间状态或输出数据。
    models = (AuditLog, AuditLogArchive) if include_archived else (AuditLog,)
    # 遍历 models，逐项执行当前集合的处理逻辑。
    for model in models:
        # 准备 comparison，作为当前流程的中间状态或输出数据。
        comparison = model.created_at < _db_time(boundary) if before else model.created_at >= _db_time(boundary)
        # 准备 order，作为当前流程的中间状态或输出数据。
        order = (model.created_at.desc(), model.id.desc()) if before else (model.created_at, model.id)
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        columns: list[Any] = [model.id, model.created_at, model.prev_hash, model.log_hash]
        # 依据 model、AuditLogArchive 区分处理路径，保证 _edge_entry 只执行适用分支
        if model is AuditLogArchive:
            # 通过 columns.extend 维护 _edge_entry 的阶段集合，使后续成员处理基于最新状态
            columns.extend([model.enterprise_id, model.storage_tier, model.manifest_id, model.payload_sha256])
        # 异步调用完成后保留 row，供 _edge_entry 后续步骤使用
        row = await db.scalar(
            select(model)
            .options(load_only(*columns, raiseload=True))
            .where(_scope_predicate(model, enterprise_id), comparison)
            .order_by(*order)
            .limit(1)
        )
        # 根据 row is not None 选择对应业务分支。
        if row is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            candidates.append(row)
    # 根据 not candidates 选择对应业务分支。
    if not candidates:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None, []
    # 调用 sort 完成当前阶段的外部交互或状态处理。
    candidates.sort(key=lambda row: (_as_utc(row.created_at), row.id), reverse=before)
    # 准备 row，作为当前流程的中间状态或输出数据。
    row = candidates[0]
    # 根据 isinstance(row, AuditLogArchive) and row.storage_tier == 'cold' 选择对应业务分支。
    if isinstance(row, AuditLogArchive) and row.storage_tier == "cold":
        # 调用 _hydrate_cold_rows 获取 (hydrated, errors)，供后续业务分支继续处理。
        hydrated, errors = await _hydrate_cold_rows(db, [row])
        # 调用 get 获取 data，供后续业务分支继续处理。
        data = hydrated.get(row.id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            AuditEntry(row.id, "cold", data, row.manifest_id) if data is not None else None,
            errors,
        )
    # 准备 tier，作为当前流程的中间状态或输出数据。
    tier = row.storage_tier if isinstance(row, AuditLogArchive) else "hot"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return AuditEntry(
        row.id,
        tier,
        {"log_hash": row.log_hash, "prev_hash": row.prev_hash},
        getattr(row, "manifest_id", None),
    ), []


# 业务意图：Execute one bounded-range verification without mutating audit facts.
@bounded_work
async def execute_integrity_run(db: AsyncSession, run: AuditIntegrityVerificationRun) -> None:
    """Execute one bounded-range verification without mutating audit facts.

    执行一次有界区间校验，不改审计事实。
    先核区间内 prev_hash/log_hash，再用区间外前驱/后继检查断链。
    状态：存在哈希/清单完整性错误为 failed；仅归档读取不全为 incomplete；否则 passed。
    """

    # 准备 run.status，作为当前流程的中间状态或输出数据。
    run.status = "running"
    # 调用 _db_time 获取 run.started_at，供后续业务分支继续处理。
    run.started_at = _db_time(utc_now())
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 准备 archive_errors，作为当前流程的中间状态或输出数据。
    archive_errors: list[dict[str, Any]] = []
    # 调用 load_audit_entries 获取 (entries, errors)，供后续业务分支继续处理。
    entries, errors = await load_audit_entries(
        db,
        enterprise_id=run.enterprise_id,
        start_at=_as_utc(run.start_at),
        end_at=_as_utc(run.end_at),
        include_archived=run.include_archived,
    )
    # 调用 extend 完成当前阶段的外部交互或状态处理。
    archive_errors.extend(errors)
    # 准备 predecessor，作为当前流程的中间状态或输出数据。
    predecessor = None
    # 准备 successor，作为当前流程的中间状态或输出数据。
    successor = None
    # 前驱锚点用于确认本区间第一条的 prev_hash 仍指向区间外上一跳。
    if run.start_at is not None:
        # 调用 _edge_entry 获取 (predecessor, errors)，供后续业务分支继续处理。
        predecessor, errors = await _edge_entry(
            db,
            enterprise_id=run.enterprise_id,
            boundary=_as_utc(run.start_at),
            before=True,
            include_archived=run.include_archived,
        )
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        archive_errors.extend(errors)
    # 根据 run.end_at is not None 选择对应业务分支。
    if run.end_at is not None:
        # 调用 _edge_entry 获取 (successor, errors)，供后续业务分支继续处理。
        successor, errors = await _edge_entry(
            db,
            enterprise_id=run.enterprise_id,
            boundary=_as_utc(run.end_at),
            before=False,
            include_archived=run.include_archived,
        )
        # 调用 extend 完成当前阶段的外部交互或状态处理。
        archive_errors.extend(errors)

    # 逐条核对 prev_hash 并重算 log_hash，定位被篡改或错序的记录。
    integrity_errors: list[dict[str, Any]] = []
    # 准备 expected_prev，作为当前流程的中间状态或输出数据。
    expected_prev = predecessor.data.get("log_hash") if predecessor else None
    # 遍历 entries，逐项执行当前集合的处理逻辑。
    for entry in entries:
        # 调用 get 获取 actual_prev，供后续业务分支继续处理。
        actual_prev = entry.data.get("prev_hash")
        # 根据 actual_prev != expected_prev 选择对应业务分支。
        if actual_prev != expected_prev:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            integrity_errors.append(
                {
                    "error": "prev_hash_mismatch",
                    "log_id": entry.id,
                    "storage_tier": entry.storage_tier,
                    "expected": expected_prev,
                    "actual": actual_prev,
                }
            )
        # 调用 verify_log_hash 获取 hash_error，供后续业务分支继续处理。
        hash_error = verify_log_hash(entry.data)
        # 根据 hash_error is not None 选择对应业务分支。
        if hash_error is not None:
            # 根据 hash_error['error'] == 'hash_mismatch' 选择对应业务分支。
            if hash_error["error"] == "hash_mismatch":
                # 调用 pop 获取 hash_error['expected']，供后续业务分支继续处理。
                hash_error["expected"] = hash_error.pop("expected_hash")
                # 调用 pop 获取 hash_error['actual']，供后续业务分支继续处理。
                hash_error["actual"] = hash_error.pop("actual_hash")
            # 调用 append 完成当前阶段的外部交互或状态处理。
            integrity_errors.append({**hash_error, "storage_tier": entry.storage_tier})
        # 调用 get 获取 expected_prev，供后续业务分支继续处理。
        expected_prev = entry.data.get("log_hash")
    # 根据 successor is not None and successor.data.get('prev_hash') != expected_prev 选择对应业务分支。
    if successor is not None and successor.data.get("prev_hash") != expected_prev:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        integrity_errors.append(
            {
                "error": "successor_anchor_mismatch",
                "log_id": successor.id,
                "expected": expected_prev,
                "actual": successor.data.get("prev_hash"),
            }
        )

    # 准备 archive_integrity_codes，作为当前流程的中间状态或输出数据。
    archive_integrity_codes = {
        "manifest_scope_mismatch",
        "manifest_object_key_mismatch",
        "archive_record_missing",
        "archive_record_digest_mismatch",
        "archive_integrity_error",
    }
    # 准备 archive_integrity_errors，作为当前流程的中间状态或输出数据。
    archive_integrity_errors = [item for item in archive_errors if item.get("error") in archive_integrity_codes]
    # 准备 archive_incomplete_errors，作为当前流程的中间状态或输出数据。
    archive_incomplete_errors = [item for item in archive_errors if item.get("error") not in archive_integrity_codes]
    # 准备 all_errors，作为当前流程的中间状态或输出数据。
    all_errors = integrity_errors + archive_integrity_errors + archive_incomplete_errors
    # 准备 run.predecessor_hash，作为当前流程的中间状态或输出数据。
    run.predecessor_hash = predecessor.data.get("log_hash") if predecessor else None
    # 准备 run.successor_hash，作为当前流程的中间状态或输出数据。
    run.successor_hash = successor.data.get("log_hash") if successor else None
    # 调用 len 获取 run.total_records，供后续业务分支继续处理。
    run.total_records = len(entries)
    # 调用 sum 获取 run.hot_records，供后续业务分支继续处理。
    run.hot_records = sum(item.storage_tier == "hot" for item in entries)
    # 调用 sum 获取 run.warm_records，供后续业务分支继续处理。
    run.warm_records = sum(item.storage_tier == "warm" for item in entries)
    # 调用 sum 获取 run.cold_records，供后续业务分支继续处理。
    run.cold_records = sum(item.storage_tier == "cold" for item in entries)
    # 调用 len 获取 run.broken_records，供后续业务分支继续处理。
    run.broken_records = len({item.get("log_id") for item in integrity_errors if item.get("log_id")})
    # 调用 sum 获取 run.manifest_errors，供后续业务分支继续处理。
    run.manifest_errors = sum(
        "manifest" in item.get("error", "") or "manifest" in item.get("reason", "") for item in archive_errors
    )
    # 调用 sum 获取 run.archive_read_errors，供后续业务分支继续处理。
    run.archive_read_errors = sum(item.get("error") == "archive_read_error" for item in archive_errors)
    # 完整性错误优先于归档读失败：前者 failed，后者最多 incomplete。
    run.status = (
        "failed"
        if integrity_errors or archive_integrity_errors
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "incomplete"
        if archive_incomplete_errors
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "passed"
    )
    # 准备 run.result_detail，作为当前流程的中间状态或输出数据。
    run.result_detail = {
        "canonicalization_version": AUDIT_HASH_CANONICALIZATION_VERSION,
        "coverage": "hot_warm_cold" if run.include_archived else "hot_only",
        "first_record_hash": entries[0].data.get("log_hash") if entries else None,
        "last_record_hash": entries[-1].data.get("log_hash") if entries else None,
        "first_error": all_errors[0] if all_errors else None,
        "errors": all_errors,
        "external_anchor_status": "not_configured",
    }
    # 准备 run.error_detail，作为当前流程的中间状态或输出数据。
    run.error_detail = None
    # 调用 _db_time 获取 run.finished_at，供后续业务分支继续处理。
    run.finished_at = _db_time(utc_now())


# 业务意图：构造完整性任务的规范载荷，供幂等哈希使用。
def _job_payload(
    *,
    chain_scope: str,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    include_archived: bool,
) -> dict[str, Any]:
    """构造完整性任务的规范载荷，供幂等哈希使用。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "chain_scope": chain_scope,
        "enterprise_id": enterprise_id,
        "start_at": _as_utc(start_at).isoformat() if start_at else None,
        "end_at": _as_utc(end_at).isoformat() if end_at else None,
        "include_archived": include_archived,
        "canonicalization_version": AUDIT_HASH_CANONICALIZATION_VERSION,
    }


# 业务意图：创建完整性校验任务，状态为 queued。
async def create_integrity_run(
    db: AsyncSession,
    *,
    requested_by: int,
    idempotency_key: str,
    chain_scope: str,
    enterprise_id: int | None,
    start_at: datetime | None,
    end_at: datetime | None,
    include_archived: bool,
    retry_of: str | None = None,
) -> AuditIntegrityVerificationRun:
    """创建完整性校验任务，状态为 queued。

    调用方：POST 审计完整性校验 API。
    同一 requested_by + Idempotency-Key 且载荷相同则返回原任务；载荷不同则 409。
    同一范围若已有 queued/running 任务也 409，避免并行打满冷存储。
    """
    # 调用 _job_payload 获取 payload，供后续业务分支继续处理。
    payload = _job_payload(
        chain_scope=chain_scope,
        enterprise_id=enterprise_id,
        start_at=start_at,
        end_at=end_at,
        include_archived=include_archived,
    )
    # 调用 _canonical_hash 获取 digest，供后续业务分支继续处理。
    digest = _canonical_hash(payload)
    # 调用 scalar 获取 existing，供后续业务分支继续处理。
    existing: AuditIntegrityVerificationRun | None = await db.scalar(
        select(AuditIntegrityVerificationRun).where(
            AuditIntegrityVerificationRun.requested_by == requested_by,
            AuditIntegrityVerificationRun.idempotency_key == idempotency_key,
        )
    )
    # 幂等键复用但载荷变了，视为客户端冲突而不是静默覆盖。
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 根据 existing.payload_hash != digest 选择对应业务分支。
        if existing.payload_hash != digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AuditComplianceError("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key payload conflict", status_code=409)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing
    # 调用 scalar 获取 running，供后续业务分支继续处理。
    running = await db.scalar(
        select(AuditIntegrityVerificationRun.id).where(
            AuditIntegrityVerificationRun.chain_scope == chain_scope,
            (
                AuditIntegrityVerificationRun.enterprise_id.is_(None)
                if enterprise_id is None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else AuditIntegrityVerificationRun.enterprise_id == enterprise_id
            ),
            AuditIntegrityVerificationRun.start_at == _db_time(start_at),
            AuditIntegrityVerificationRun.end_at == _db_time(end_at),
            # 同一链、同一时间窗只允许一个在途任务。
            AuditIntegrityVerificationRun.status.in_(("queued", "running")),
        )
    )
    # 根据 running is not None 选择对应业务分支。
    if running is not None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AuditComplianceError(
            "AUDIT_VERIFICATION_ALREADY_RUNNING",
            "An integrity verification is already running for this range",
            status_code=409,
        )
    # 调用 AuditIntegrityVerificationRun 获取 run，供后续业务分支继续处理。
    run = AuditIntegrityVerificationRun(
        id=str(uuid4()),
        enterprise_id=enterprise_id,
        chain_scope=chain_scope,
        idempotency_key=idempotency_key,
        payload_hash=digest,
        canonicalization_version=AUDIT_HASH_CANONICALIZATION_VERSION,
        include_archived=include_archived,
        start_at=_db_time(start_at),
        end_at=_db_time(end_at),
        scope_snapshot=payload,
        status="queued",
        requested_by=requested_by,
        retry_of=retry_of,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(run)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 调用 scalar 获取 existing，供后续业务分支继续处理。
        existing = await db.scalar(
            select(AuditIntegrityVerificationRun).where(
                AuditIntegrityVerificationRun.requested_by == requested_by,
                AuditIntegrityVerificationRun.idempotency_key == idempotency_key,
            )
        )
        # 根据 existing is None 选择对应业务分支。
        if existing is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 根据 existing.payload_hash != digest 选择对应业务分支。
        if existing.payload_hash != digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AuditComplianceError(
                "IDEMPOTENCY_KEY_REUSED",
                "Idempotency-Key payload conflict",
                status_code=409,
            ) from exc
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return run


# 业务意图：汇总热/温/冷数量、特权操作与最近一次校验。
async def compliance_summary(db: AsyncSession, *, enterprise_id: int | None, platform_scope: bool) -> dict[str, Any]:
    """汇总热/温/冷数量、特权操作与最近一次校验。

    调用方：GET 合规摘要。platform_scope 统计全平台，否则只看本企业企业链。
    最近 30 天按 created_at 统计。
    """

    # 业务意图：按当前摘要范围生成模型过滤条件。
    def scoped(model):
        """按当前摘要范围生成模型过滤条件。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [] if platform_scope else [_scope_predicate(model, enterprise_id)]

    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 调用 _db_time 获取 thirty_days_ago，供后续业务分支继续处理。
    thirty_days_ago = _db_time(now - timedelta(days=30))
    # 准备 hot，作为当前流程的中间状态或输出数据。
    hot = await db.scalar(select(func.count()).select_from(AuditLog).where(*scoped(AuditLog))) or 0
    # 准备 warm，作为当前流程的中间状态或输出数据。
    warm = (
        await db.scalar(
            select(func.count())
            .select_from(AuditLogArchive)
            .where(*scoped(AuditLogArchive), AuditLogArchive.storage_tier == "warm")
        )
        or 0
    )
    # 准备 cold，作为当前流程的中间状态或输出数据。
    cold = (
        await db.scalar(
            select(func.count())
            .select_from(AuditLogArchive)
            .where(*scoped(AuditLogArchive), AuditLogArchive.storage_tier == "cold")
        )
        or 0
    )
    # 准备 privileged，作为当前流程的中间状态或输出数据。
    privileged = (
        await db.scalar(
            select(func.count()).select_from(AuditLog).where(*scoped(AuditLog), AuditLog.is_privileged.is_(True))
        )
        or 0
    ) + (
        await db.scalar(
            select(func.count())
            .select_from(AuditLogArchive)
            .where(*scoped(AuditLogArchive), AuditLogArchive.is_privileged.is_(True))
        )
        or 0
    )
    # 准备 recent，作为当前流程的中间状态或输出数据。
    recent = (
        await db.scalar(
            select(func.count()).select_from(AuditLog).where(*scoped(AuditLog), AuditLog.created_at >= thirty_days_ago)
        )
        or 0
    ) + (
        await db.scalar(
            select(func.count())
            .select_from(AuditLogArchive)
            .where(*scoped(AuditLogArchive), AuditLogArchive.created_at >= thirty_days_ago)
        )
        or 0
    )
    # 准备 manifest_conditions，作为当前流程的中间状态或输出数据。
    manifest_conditions = [ArchiveManifest.record_type == "audit_log"]
    # 根据 not platform_scope 选择对应业务分支。
    if not platform_scope:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        manifest_conditions.append(_scope_predicate(ArchiveManifest, enterprise_id))
    # 准备 manifests，作为当前流程的中间状态或输出数据。
    manifests = await db.scalar(select(func.count()).select_from(ArchiveManifest).where(*manifest_conditions)) or 0
    # 准备 run_conditions，作为当前流程的中间状态或输出数据。
    run_conditions = (
        []
        if platform_scope
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else [
            AuditIntegrityVerificationRun.enterprise_id == enterprise_id,
            AuditIntegrityVerificationRun.chain_scope == "enterprise",
        ]
    )
    # 调用 scalar 获取 latest，供后续业务分支继续处理。
    latest = await db.scalar(
        select(AuditIntegrityVerificationRun)
        .where(*run_conditions)
        .order_by(AuditIntegrityVerificationRun.created_at.desc())
        .limit(1)
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "scope": "platform" if platform_scope else f"enterprise:{enterprise_id}",
        "total_logs": hot + warm + cold,
        "privileged_operations": privileged,
        "last_30_days": recent,
        "storage": {"hot": hot, "warm": warm, "cold": cold, "manifests": manifests},
        "latest_verification": serialize_integrity_run(latest) if latest else None,
        "watermark_at": now.isoformat(),
        "data_fresh_until": now.isoformat(),
        "is_stale": False,
        "definition_version": "audit-compliance-summary-v1",
    }


# 业务意图：序列化完整性任务，供 API 与摘要复用。
def serialize_integrity_run(run: AuditIntegrityVerificationRun) -> dict[str, Any]:
    """序列化完整性任务，供 API 与摘要复用。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "id": run.id,
        "status": run.status,
        "chain_scope": run.chain_scope if run.chain_scope == "system" else f"enterprise:{run.enterprise_id}",
        "enterprise_id": run.enterprise_id,
        "start_at": _as_utc(run.start_at).isoformat() if run.start_at else None,
        "end_at": _as_utc(run.end_at).isoformat() if run.end_at else None,
        "include_archived": run.include_archived,
        "canonicalization_version": run.canonicalization_version,
        "predecessor_hash": run.predecessor_hash,
        "successor_hash": run.successor_hash,
        "total_records": run.total_records,
        "hot_records": run.hot_records,
        "warm_records": run.warm_records,
        "cold_records": run.cold_records,
        "broken_records": run.broken_records,
        "manifest_errors": run.manifest_errors,
        "archive_read_errors": run.archive_read_errors,
        "result_detail": run.result_detail,
        "error_detail": run.error_detail,
        "requested_by": run.requested_by,
        "retry_of": run.retry_of,
        "started_at": _as_utc(run.started_at).isoformat() if run.started_at else None,
        "finished_at": _as_utc(run.finished_at).isoformat() if run.finished_at else None,
        "created_at": _as_utc(run.created_at).isoformat() if run.created_at else None,
    }


# 业务意图：序列化报表任务。已过期的 completed 对外显示为 expired。
def serialize_report_job(job: AuditComplianceReportJob) -> dict[str, Any]:
    """序列化报表任务。已过期的 completed 对外显示为 expired。"""
    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 调用 bool 获取 expired，供后续业务分支继续处理。
    expired = bool(job.expires_at and _as_utc(job.expires_at) <= now)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "id": job.id,
        "report_type": job.report_type,
        "scope": job.scope_type if job.scope_type != "enterprise" else f"enterprise:{job.enterprise_id}",
        "enterprise_id": job.enterprise_id,
        "filter_snapshot": job.filter_snapshot,
        "status": "expired" if expired and job.status == "completed" else job.status,
        "row_count": job.row_count,
        "file_sha256": job.file_sha256,
        "requested_by": job.requested_by,
        "retry_of": job.retry_of,
        "expires_at": _as_utc(job.expires_at).isoformat() if job.expires_at else None,
        "error_detail": job.error_detail,
        "started_at": _as_utc(job.started_at).isoformat() if job.started_at else None,
        "finished_at": _as_utc(job.finished_at).isoformat() if job.finished_at else None,
        "created_at": _as_utc(job.created_at).isoformat() if job.created_at else None,
        "download_ready": job.status == "completed" and not expired and bool(job.file_key),
    }


# 业务意图：创建合规报表任务，状态为 queued。
async def create_report_job(
    db: AsyncSession,
    *,
    requested_by: int,
    idempotency_key: str,
    report_type: str,
    scope_type: str,
    enterprise_id: int | None,
    filters: dict[str, Any],
    retry_of: str | None = None,
) -> AuditComplianceReportJob:
    """创建合规报表任务，状态为 queued。

    调用方：POST 合规报表 API。幂等规则与完整性任务相同。
    实际导出去 queued 后由 run_audit_compliance_jobs_pass 执行。
    """
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "report_type": report_type,
        "scope_type": scope_type,
        "enterprise_id": enterprise_id,
        "filters": filters,
        "report_definition_version": "audit-compliance-report-v1",
    }
    # 调用 _canonical_hash 获取 digest，供后续业务分支继续处理。
    digest = _canonical_hash(payload)
    # 调用 scalar 获取 existing，供后续业务分支继续处理。
    existing: AuditComplianceReportJob | None = await db.scalar(
        select(AuditComplianceReportJob).where(
            AuditComplianceReportJob.requested_by == requested_by,
            AuditComplianceReportJob.idempotency_key == idempotency_key,
        )
    )
    # 根据 existing is not None 选择对应业务分支。
    if existing is not None:
        # 根据 existing.payload_hash != digest 选择对应业务分支。
        if existing.payload_hash != digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AuditComplianceError("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key payload conflict", status_code=409)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing
    # 调用 AuditComplianceReportJob 获取 job，供后续业务分支继续处理。
    job = AuditComplianceReportJob(
        id=str(uuid4()),
        report_type=report_type,
        scope_type=scope_type,
        enterprise_id=enterprise_id,
        idempotency_key=idempotency_key,
        payload_hash=digest,
        filter_snapshot=payload,
        status="queued",
        requested_by=requested_by,
        retry_of=retry_of,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(job)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except IntegrityError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 调用 scalar 获取 existing，供后续业务分支继续处理。
        existing = await db.scalar(
            select(AuditComplianceReportJob).where(
                AuditComplianceReportJob.requested_by == requested_by,
                AuditComplianceReportJob.idempotency_key == idempotency_key,
            )
        )
        # 根据 existing is None 选择对应业务分支。
        if existing is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 根据 existing.payload_hash != digest 选择对应业务分支。
        if existing.payload_hash != digest:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise AuditComplianceError(
                "IDEMPOTENCY_KEY_REUSED",
                "Idempotency-Key payload conflict",
                status_code=409,
            ) from exc
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return existing
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return job


# 业务意图：导出 detail 前脱敏并截断到 1000 字符，避免报表带出密钥。
def _safe_detail(value: Any) -> str:
    """导出 detail 前脱敏并截断到 1000 字符，避免报表带出密钥。"""
    # 准备 masked，作为当前流程的中间状态或输出数据。
    masked = mask_sensitive_fields(value) if isinstance(value, dict) else value
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(masked, ensure_ascii=False, sort_keys=True, default=str)[:1000]


# 业务意图：按规则给审计记录打风险原因。
class _RiskIntervals:
    """Remember only the latest threshold timestamps and merge overlapping risk intervals."""

    def __init__(self, threshold: int, minutes: int):
        self.threshold = threshold
        self.period = timedelta(minutes=minutes)
        self.recent: dict[tuple, deque[datetime]] = {}
        self.ranges: dict[tuple, list[tuple[datetime, datetime]]] = {}

    def observe(self, key: tuple, occurred: datetime) -> None:
        if key not in self.recent:
            self.recent[key] = deque(maxlen=self.threshold)
        times = self.recent[key]
        times.append(occurred)
        if len(times) < self.threshold or times[0] < occurred - self.period:
            return
        end = times[0] + self.period
        spans = self.ranges.setdefault(key, [])
        if spans and spans[-1][1] >= occurred:
            spans[-1] = spans[-1][0], end
        else:
            spans.append((occurred, end))

    def contains(self, key: tuple, occurred: datetime) -> bool:
        spans = self.ranges.get(key)
        if not spans:
            return False
        index = bisect_right(spans, occurred, key=lambda pair: pair[0]) - 1
        return index >= 0 and occurred <= spans[index][1]


class _RiskProfile:
    """Use two chronological passes so ties across pages have the same inclusive window."""

    def __init__(self, timezone_name: str):
        self.local_zone: tzinfo
        try:
            self.local_zone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError:
            self.local_zone = UTC
        self.failures = _RiskIntervals(5, 10)
        self.activity = _RiskIntervals(100, 5)
        self.by_ip: dict[Any, Counter] = {}
        self.totals: Counter = Counter()

    def observe(self, page: list[AuditEntry]) -> None:
        for entry in page:
            user = entry.data.get("user_id")
            ip = entry.data.get("ip_address")
            self.totals[user] += 1
            if user not in self.by_ip:
                self.by_ip[user] = Counter()
            self.by_ip[user][ip] += 1
            at = _as_utc(entry.data["created_at"])
            self.activity.observe((user, ip), at)
            if int(entry.data.get("response_status") or 0) >= 400:
                self.failures.observe((user, ip), at)

    def finish(self) -> None:
        self.activity.recent.clear()
        self.failures.recent.clear()

    def reasons(self, entry: AuditEntry) -> list[str]:
        reasons: list[str] = []
        if int(entry.data.get("response_status") or 0) >= 400:
            reasons.append("failed_access")
        at = _as_utc(entry.data["created_at"])
        if not 6 <= at.astimezone(self.local_zone).hour < 22:
            reasons.append("outside_working_hours")
        if entry.data.get("resource_type") in {
            "credential",
            "api_key",
            "access_key",
            "role",
            "ip_whitelist",
            "provider_account",
        }:
            reasons.append("sensitive_resource")
        user = entry.data.get("user_id")
        ip = entry.data.get("ip_address")
        if self.failures.contains((user, ip), at):
            reasons.append("repeated_failures")
        if self.activity.contains((user, ip), at):
            reasons.append("high_frequency")
        counts = self.by_ip[user]
        total = self.totals[user]
        if len(counts) >= 3 and total >= 10 and counts[ip] * 10 <= total:
            reasons.append("unusual_ip")
        return reasons


def _risk_reasons(entries: list[AuditEntry], timezone_name: str) -> dict[int, list[str]]:
    profile = _RiskProfile(timezone_name)
    profile.observe(sorted(entries, key=lambda entry: _as_utc(entry.data["created_at"])))
    return {entry.id: reasons for entry in entries if (reasons := profile.reasons(entry))}


_RISK_SEVERITY = {
    "failed_access": "low",
    "outside_working_hours": "low",
    "sensitive_resource": "medium",
    "repeated_failures": "high",
    "high_frequency": "high",
    "unusual_ip": "high",
}
# 准备 _RISK_SEVERITY_ORDER，作为当前流程的中间状态或输出数据。
_RISK_SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}


# 业务意图：按原因取最高严重级别。
def _risk_severity(reasons: list[str]) -> str:
    """按原因取最高严重级别。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return max(
        (_RISK_SEVERITY.get(reason, "low") for reason in reasons),
        key=_RISK_SEVERITY_ORDER.__getitem__,
        default="low",
    )


# 业务意图：执行报表任务：筛记录、写 CSV、登记摘要与过期时间。
async def _report_pages(db, job, filters, cached):
    """Merge chronological hot and archive cursors with at most one page per tier in memory."""

    def selected(entry: AuditEntry) -> bool:
        return all(
            filters.get(key) in (None, "") or entry.data.get(key) == filters[key]
            for key in ("user_id", "resource_type", "action", "response_status")
        )

    if cached is not None:
        for start in range(0, len(cached), settings.BULK_READ_BATCH_SIZE):
            yield [entry for entry in cached[start : start + settings.BULK_READ_BATCH_SIZE] if selected(entry)]
        return

    async def entries(model):
        conditions = _range_predicates(model, _as_utc(filters.get("start_at")), _as_utc(filters.get("end_at")))
        if job.scope_type != "platform":
            conditions.append(_scope_predicate(model, job.enterprise_id))
        query = select(model).where(*conditions)
        total = int(await db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0)
        async for page in query_pages(db, query, keys=[model.created_at, model.id], total=total):
            hydrated, errors = await _hydrate_cold_rows(
                db,
                [row for row in page if model is AuditLogArchive and row.storage_tier == "cold"],
            )
            if errors:
                raise AuditComplianceError("AUDIT_ARCHIVE_UNAVAILABLE", "Archive data unavailable", status_code=503)
            for row in page:
                tier = "hot" if model is AuditLog else row.storage_tier
                data = hydrated.get(row.id) if tier == "cold" else _model_data(row)
                db.expunge(row)
                if data is None:
                    raise AuditComplianceError("AUDIT_ARCHIVE_UNAVAILABLE", "Missing audit record", status_code=503)
                entry = AuditEntry(row.id, tier, data, getattr(row, "manifest_id", None))
                if selected(entry):
                    yield entry

    cursors = [entries(AuditLog), entries(AuditLogArchive)]
    try:
        heads = [await anext(cursor, None) for cursor in cursors]
        batch = []
        while any(heads):
            index, next_entry = min(
                ((i, entry) for i, entry in enumerate(heads) if entry is not None),
                key=lambda pair: (_as_utc(pair[1].data["created_at"]), pair[1].id),
            )
            batch.append(next_entry)
            heads[index] = await anext(cursors[index], None)
            if len(batch) == settings.BULK_READ_BATCH_SIZE:
                yield batch
                batch = []
        if batch:
            yield batch
    finally:
        for cursor in cursors:
            await cursor.aclose()


@bounded_work
async def execute_report_job(db: AsyncSession, job: AuditComplianceReportJob) -> None:
    """Retain the integrity check limits, but page a larger authorized report instead of truncating it."""
    job.status = "running"
    job.started_at = _db_time(utc_now())
    await db.flush()
    filters = job.filter_snapshot.get("filters", {})
    cached: list[AuditEntry] | None
    try:
        cached, archive_errors = await load_audit_entries(
            db,
            enterprise_id=job.enterprise_id,
            start_at=_as_utc(filters.get("start_at")),
            end_at=_as_utc(filters.get("end_at")),
            include_archived=True,
            platform_scope=job.scope_type == "platform",
        )
        if archive_errors:
            raise AuditComplianceError("AUDIT_ARCHIVE_UNAVAILABLE", json.dumps(archive_errors)[:4000], status_code=503)
    except ApiBoundaryError as exc:
        if exc.code not in {"AUDIT_REPORT_TOO_LARGE", "BULK_INPUT_TOO_LARGE"}:
            raise
        cached = None
    profile = None
    if job.report_type == "risk_access":
        enterprise = await db.get(Enterprise, job.enterprise_id) if job.enterprise_id is not None else None
        profile = _RiskProfile(enterprise.financial_timezone if enterprise else "UTC")
        async for batch in _report_pages(db, job, filters, cached):
            profile.observe(batch)
        profile.finish()
    fields = [
        "audit_id",
        "storage_tier",
        "created_at",
        "operator",
        "operator_role",
        "user_id",
        "enterprise_id",
        "action",
        "resource_type",
        "resource_id",
        "target_type",
        "target_id",
        "ip_address",
        "user_agent",
        "response_status",
        "trace_id",
        "is_privileged",
        "risk_reasons",
        "risk_severity",
        "detail_summary",
    ]
    # 报表根目录在配置中；file_key 只用任务 id，避免用户输入进入路径。
    root = Path(settings.AUDIT_COMPLIANCE_REPORT_ROOT).resolve()
    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    root.mkdir(parents=True, exist_ok=True)
    # 准备 file_key，作为当前流程的中间状态或输出数据。
    file_key = f"{job.id}.csv"
    # 调用 resolve 获取 destination，供后续业务分支继续处理。
    destination = (root / file_key).resolve()
    # 调用 relative_to 完成当前阶段的外部交互或状态处理。
    destination.relative_to(root)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with atomic_text_output(destination, bom=True) as handle:
        # 调用 writer 获取 writer，供后续业务分支继续处理。
        writer = csv.writer(handle)
        # 调用 writerow 完成当前阶段的外部交互或状态处理。
        writer.writerow(["# report_id", job.id])
        # 调用 writerow 完成当前阶段的外部交互或状态处理。
        writer.writerow(["# generated_at", utc_now().isoformat()])
        # 调用 writerow 完成当前阶段的外部交互或状态处理。
        writer.writerow(["# report_type", job.report_type])
        # 调用 writerow 完成当前阶段的外部交互或状态处理。
        writer.writerow(
            ["# scope", job.scope_type if job.scope_type != "enterprise" else f"enterprise:{job.enterprise_id}"]
        )
        # 调用 writerow 完成当前阶段的外部交互或状态处理。
        writer.writerow(["# filter_snapshot", json.dumps(job.filter_snapshot, ensure_ascii=False, sort_keys=True)])
        # 调用 DictWriter 获取 dict_writer，供后续业务分支继续处理。
        dict_writer = csv.DictWriter(handle, fieldnames=fields)
        # 调用 writeheader 完成当前阶段的外部交互或状态处理。
        dict_writer.writeheader()
        # 遍历 entries，逐项执行当前集合的处理逻辑。
        row_count = 0
        async for entries in _report_pages(db, job, filters, cached):
            risk: dict[int, list[str]] = {}
            if job.report_type == "privileged_operations":
                entries = [entry for entry in entries if entry.data.get("is_privileged")]
            elif profile is not None:
                risk = {entry.id: reasons for entry in entries if (reasons := profile.reasons(entry))}
                entries = [
                    entry
                    for entry in entries
                    if entry.id in risk
                    and (not filters.get("risk_rule") or filters["risk_rule"] in risk[entry.id])
                    and (not filters.get("severity") or _risk_severity(risk[entry.id]) == filters["severity"])
                ]
            row_count += len(entries)
            ids = {entry.data["user_id"] for entry in entries if entry.data.get("user_id")}
            user_snapshots = {}
            if ids:
                users = (await db.execute(select(User.id, User.username, User.role).where(User.id.in_(ids)))).all()
                user_snapshots.update({user.id: (user.username, user.role) for user in users})
            for entry in entries:
                # 准备 data，作为当前流程的中间状态或输出数据。
                data = entry.data
                # 系统记录没有用户 ID，保持原有 system 展示默认值。
                operator_id = data.get("user_id")
                # 保存 operator_snapshot 的阶段状态，供 execute_report_job 后续判断与输出复用
                operator_snapshot = (
                    user_snapshots.get(operator_id, ("system", "system"))
                    if operator_id is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else ("system", "system")
                )
                # 调用 writerow 完成当前阶段的外部交互或状态处理。
                dict_writer.writerow(
                    spreadsheet_row(
                        {
                            "audit_id": entry.id,
                            "storage_tier": entry.storage_tier,
                            "created_at": _as_utc(data["created_at"]).isoformat(),
                            "operator": operator_snapshot[0],
                            "operator_role": operator_snapshot[1],
                            "user_id": data.get("user_id"),
                            "enterprise_id": data.get("enterprise_id"),
                            "action": data.get("action"),
                            "resource_type": data.get("resource_type"),
                            "resource_id": data.get("resource_id"),
                            "target_type": data.get("target_type"),
                            "target_id": data.get("target_id"),
                            "ip_address": data.get("ip_address"),
                            "user_agent": data.get("user_agent"),
                            "response_status": data.get("response_status"),
                            "trace_id": data.get("trace_id"),
                            "is_privileged": bool(data.get("is_privileged")),
                            "risk_reasons": "|".join(risk.get(entry.id, [])),
                            "risk_severity": _risk_severity(risk.get(entry.id, [])) if entry.id in risk else "",
                            "detail_summary": _safe_detail(data.get("detail")),
                        }
                    )
                )
        # 准备 job.file_key，作为当前流程的中间状态或输出数据。
    job.file_key = file_key
    # 调用 hexdigest 获取 job.file_sha256，供后续业务分支继续处理。
    job.file_sha256 = file_sha256(destination)
    # 调用 len 获取 job.row_count，供后续业务分支继续处理。
    job.row_count = row_count
    # 准备 job.status，作为当前流程的中间状态或输出数据。
    job.status = "completed"
    # 调用 _db_time 获取 job.expires_at，供后续业务分支继续处理。
    job.expires_at = _db_time(utc_now() + timedelta(days=settings.AUDIT_COMPLIANCE_REPORT_TTL_DAYS))
    # 准备 job.error_detail，作为当前流程的中间状态或输出数据。
    job.error_detail = None
    # 调用 _db_time 获取 job.finished_at，供后续业务分支继续处理。
    job.finished_at = _db_time(utc_now())


# 业务意图：解析报表文件路径，并再次确认落在报表根目录内。
def report_path(job: AuditComplianceReportJob) -> Path:
    """解析报表文件路径，并再次确认落在报表根目录内。"""
    # 根据 not job.file_key 选择对应业务分支。
    if not job.file_key:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AuditComplianceError("AUDIT_REPORT_NOT_READY", "Report is not ready", status_code=409)
    # 调用 resolve 获取 root，供后续业务分支继续处理。
    root = Path(settings.AUDIT_COMPLIANCE_REPORT_ROOT).resolve()
    # 调用 resolve 获取 path，供后续业务分支继续处理。
    path = (root / job.file_key).resolve()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 relative_to 完成当前阶段的外部交互或状态处理。
        path.relative_to(root)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise AuditComplianceError("AUDIT_REPORT_FILE_INVALID", "Invalid report file", status_code=500) from exc
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return path


# 业务意图：删除已到期报表文件并把任务标为 expired。
async def expire_report_files(db: AsyncSession) -> int:
    """删除已到期报表文件并把任务标为 expired。

    由 run_audit_compliance_jobs_pass 在本轮任务后调用。只清磁盘与 file_key，保留任务元数据。
    """
    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 调用 all 获取 jobs，供后续业务分支继续处理。
    jobs = (
        (
            await db.execute(
                select(AuditComplianceReportJob).where(
                    AuditComplianceReportJob.status == "completed",
                    AuditComplianceReportJob.expires_at <= _db_time(now),
                )
            )
        )
        .scalars()
        .all()
    )
    # 准备 expired，作为当前流程的中间状态或输出数据。
    expired = 0
    # 遍历 jobs，逐项执行当前集合的处理逻辑。
    for job in jobs:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with item_scope("audit_report_cleanup", {"job_id": job.id, "enterprise_id": job.enterprise_id}):
            # 调用 report_path 获取 path，供后续业务分支继续处理。
            path = report_path(job)
            # 根据 path.exists() 选择对应业务分支。
            if path.exists():
                # 调用 to_thread 完成当前阶段的外部交互或状态处理。
                await asyncio.to_thread(path.unlink)
            # 准备 job.status，作为当前流程的中间状态或输出数据。
            job.status = "expired"
            # 准备 job.file_key，作为当前流程的中间状态或输出数据。
            job.file_key = None
            # 准备 expired，作为当前流程的中间状态或输出数据。
            expired += 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return expired


# 业务意图：Claim queued jobs with row locks; retries are safe through durable status.
async def run_audit_compliance_jobs_pass(db: AsyncSession) -> dict[str, int]:
    """Claim queued jobs with row locks; retries are safe through durable status.

    用行锁领取 queued 任务；状态落库后重试安全。
    调用方：background_runtime 定时任务。
    先把运行超过 1 小时仍 running 的任务退回 queued；再 SKIP LOCKED 领取一批。
    领取后先 commit 再做归档 I/O 与写报表，避免长事务拖住锁。
    """

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 调用 max 获取 limit，供后续业务分支继续处理。
    limit = max(1, int(settings.AUDIT_COMPLIANCE_JOB_BATCH_SIZE))
    # 超过 1 小时仍 running 视为工人中断，退回队列而不是标失败。
    stale_before = _db_time(utc_now() - timedelta(hours=1))
    # 调用 all 获取 stale_runs，供后续业务分支继续处理。
    stale_runs = (
        (
            await db.execute(
                select(AuditIntegrityVerificationRun).where(
                    AuditIntegrityVerificationRun.status == "running",
                    AuditIntegrityVerificationRun.started_at < stale_before,
                )
            )
        )
        .scalars()
        .all()
    )
    # 调用 all 获取 stale_reports，供后续业务分支继续处理。
    stale_reports = (
        (
            await db.execute(
                select(AuditComplianceReportJob).where(
                    AuditComplianceReportJob.status == "running",
                    AuditComplianceReportJob.started_at < stale_before,
                )
            )
        )
        .scalars()
        .all()
    )
    # 遍历 [*stale_runs, *stale_reports]，逐项执行当前集合的处理逻辑。
    # 两种任务共享调度状态，显式联合类型避免被推断为无业务字段的 ORM 基类。
    stale_tasks: list[AuditIntegrityVerificationRun | AuditComplianceReportJob] = [*stale_runs, *stale_reports]
    # 逐轮处理 stale_tasks，使 run_audit_compliance_jobs_pass 按声明的范围推进
    for stale in stale_tasks:
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result(
            "pending",
            entity="audit_integrity_run" if isinstance(stale, AuditIntegrityVerificationRun) else "audit_report_job",
            identifiers={"job_id": stale.id, "enterprise_id": stale.enterprise_id},
            reason_code="worker_interrupted_retry",
        )
        # 准备 stale.status，作为当前流程的中间状态或输出数据。
        stale.status = "queued"
        # 准备 stale.error_detail，作为当前流程的中间状态或输出数据。
        stale.error_detail = "worker_interrupted_retry"
        # 准备 stale.started_at，作为当前流程的中间状态或输出数据。
        stale.started_at = None
    # 调用 all 获取 verification_runs，供后续业务分支继续处理。
    verification_runs = (
        (
            await db.execute(
                select(AuditIntegrityVerificationRun)
                .where(AuditIntegrityVerificationRun.status == "queued")
                .order_by(AuditIntegrityVerificationRun.created_at, AuditIntegrityVerificationRun.id)
                .limit(limit)
                # SKIP LOCKED 让多工人不会领到同一行。
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    # 调用 all 获取 report_jobs，供后续业务分支继续处理。
    report_jobs = (
        (
            await db.execute(
                select(AuditComplianceReportJob)
                .where(AuditComplianceReportJob.status == "queued")
                .order_by(AuditComplianceReportJob.created_at, AuditComplianceReportJob.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    # 调用 _db_time 获取 claimed_at，供后续业务分支继续处理。
    claimed_at = _db_time(utc_now())
    # 遍历 verification_runs，逐项执行当前集合的处理逻辑。
    for claimed_run in verification_runs:
        # 准备 run.status，作为当前流程的中间状态或输出数据。
        claimed_run.status = "running"
        # 准备 run.started_at，作为当前流程的中间状态或输出数据。
        claimed_run.started_at = claimed_at
    # 遍历 report_jobs，逐项执行当前集合的处理逻辑。
    for claimed_job in report_jobs:
        # 准备 job.status，作为当前流程的中间状态或输出数据。
        claimed_job.status = "running"
        # 准备 job.started_at，作为当前流程的中间状态或输出数据。
        claimed_job.started_at = claimed_at
    # 提交及后续任意任务回滚都可能过期 ORM 对象；先冻结两个队列的标量 ID。
    verification_ids = [run.id for run in verification_runs]
    # 按此处筛选与映射规则准备 report_ids，限定后续处理的数据范围
    report_ids = [job.id for job in report_jobs]
    # 参数不可变，状态所有权防止重复领取，因此可以先提交再做慢 I/O。
    # Release claim locks before archive I/O and report generation. Parameters
    # are immutable, while status ownership prevents another worker claiming.
    await db.commit()
    # 准备 completed_verifications，作为当前流程的中间状态或输出数据。
    completed_verifications = 0
    # 准备 completed_reports，作为当前流程的中间状态或输出数据。
    completed_reports = 0
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(claimed=len(verification_runs) + len(report_jobs))
    # 使用普通 ID 逐项异步重载，前一项回滚不影响后一项领取。
    for run_id in verification_ids:
        # 调用 get 获取 run，供后续业务分支继续处理。
        run = await db.get(AuditIntegrityVerificationRun, run_id)
        # 领取后重读仍需处理任务不存在，禁止在空对象上写结果。
        if run is None:
            # 终止 run_audit_compliance_jobs_pass 此条失败路径，将异常交给调用方决定后续处理
            raise AuditComplianceError("AUDIT_VERIFICATION_NOT_FOUND", "Claimed task no longer exists", status_code=404)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 execute_integrity_run 完成当前阶段的外部交互或状态处理。
            await execute_integrity_run(db, run)
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 准备 completed_verifications，作为当前流程的中间状态或输出数据。
            completed_verifications += 1
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(succeeded=int(run.status == "passed"), failed=int(run.status != "passed"))
            # 根据 run.status != 'passed' 选择对应业务分支。
            if run.status != "passed":
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="audit_integrity_run",
                    identifiers={"run_id": run_id},
                    reason_code="integrity_" + run.status,
                )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await db.rollback()
            # 调用 get 获取 run，供后续业务分支继续处理。
            run = await db.get(AuditIntegrityVerificationRun, run_id)
            # 领取后重读仍需处理任务不存在，禁止在空对象上写结果。
            if run is None:
                # 终止 run_audit_compliance_jobs_pass 此条失败路径，将异常交给调用方决定后续处理
                raise AuditComplianceError(
                    "AUDIT_VERIFICATION_NOT_FOUND", "Claimed task no longer exists", status_code=404
                ) from exc
            # 准备 run.status，作为当前流程的中间状态或输出数据。
            run.status = "error"
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="audit_integrity_run",
                identifiers={"run_id": run_id},
                error=exc,
            )
            # 准备 run.error_detail，作为当前流程的中间状态或输出数据。
            run.error_detail = str(exc)[:4000]
            # 调用 _db_time 获取 run.finished_at，供后续业务分支继续处理。
            run.finished_at = _db_time(utc_now())
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(failed=1)
    # 验证队列回滚后也不再同步访问报告 ORM 对象。
    for job_id in report_ids:
        # 调用 get 获取 job，供后续业务分支继续处理。
        job = await db.get(AuditComplianceReportJob, job_id)
        # 领取后重读仍需处理任务不存在，禁止在空对象上写结果。
        if job is None:
            # 终止 run_audit_compliance_jobs_pass 此条失败路径，将异常交给调用方决定后续处理
            raise AuditComplianceError("AUDIT_REPORT_NOT_FOUND", "Claimed task no longer exists", status_code=404)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 execute_report_job 完成当前阶段的外部交互或状态处理。
            await execute_report_job(db, job)
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 准备 completed_reports，作为当前流程的中间状态或输出数据。
            completed_reports += 1
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(succeeded=1)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await db.rollback()
            # 调用 get 获取 job，供后续业务分支继续处理。
            job = await db.get(AuditComplianceReportJob, job_id)
            # 领取后重读仍需处理任务不存在，禁止在空对象上写结果。
            if job is None:
                # 终止 run_audit_compliance_jobs_pass 此条失败路径，将异常交给调用方决定后续处理
                raise AuditComplianceError(
                    "AUDIT_REPORT_NOT_FOUND", "Claimed task no longer exists", status_code=404
                ) from exc
            # 准备 job.status，作为当前流程的中间状态或输出数据。
            job.status = "error"
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="audit_report_job",
                identifiers={"job_id": job_id},
                error=exc,
            )
            # 准备 job.error_detail，作为当前流程的中间状态或输出数据。
            job.error_detail = str(exc)[:4000]
            # 调用 _db_time 获取 job.finished_at，供后续业务分支继续处理。
            job.finished_at = _db_time(utc_now())
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await db.commit()
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(failed=1)
    # 调用 expire_report_files 获取 expired，供后续业务分支继续处理。
    expired = await expire_report_files(db)
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await db.commit()
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(
        claimed=expired,
        succeeded=expired,
        details={"verifications": completed_verifications, "reports": completed_reports, "expired_reports": expired},
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "verifications": completed_verifications,
        "reports": completed_reports,
        "expired_reports": expired,
    }
