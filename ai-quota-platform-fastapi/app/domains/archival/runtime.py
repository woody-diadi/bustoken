"""Recoverable V2 hot/warm/cold archival pipeline.

Usage records remain as compact accounting index rows because quota ledgers,
reversals, and reconciliation facts reference their stable identifiers. Their
full snapshots move to compressed warm storage and then to verified cold files.
Audit logs move from the active table to the archive table; old archive rows
retain a searchable index while their full payload moves to cold files.

可恢复的热/温/冷归档。用量记录保留精简索引供账本对账；审计日志先迁归档表，再把完整载荷写入校验过的冷文件。
"""

# 模块说明：实现 runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 runtime 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable, Iterable, Sequence 依赖，使 runtime 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Iterable, Sequence

# 装配 asdict, dataclass 依赖，使 runtime 使用标准接口完成其职责
from dataclasses import asdict, dataclass

# 装配 UTC, date, datetime, timedelta 依赖，使 runtime 使用标准接口完成其职责
from datetime import UTC, date, datetime, timedelta

# 装配 Decimal 依赖，使 runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 gzip 依赖，使 runtime 使用标准接口完成其职责
import gzip

# 装配 hashlib 依赖，使 runtime 使用标准接口完成其职责
import hashlib

# 装配 io 依赖，使 runtime 使用标准接口完成其职责
import io

# 装配 json 依赖，使 runtime 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 runtime 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 runtime 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 runtime 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 runtime 使用标准接口完成其职责
from typing import Any

# 装配 NAMESPACE_URL, uuid4, uuid5 依赖，使 runtime 使用标准接口完成其职责
from uuid import NAMESPACE_URL, uuid4, uuid5

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, inspect, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import log_item_result

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError

# 复用共享边界 app.domains.archival.models，避免在本模块复制其规则
from app.domains.archival.models import ArchiveManifest, UsageRecordArchive

# 复用共享边界 app.domains.archival.policy，避免在本模块复制其规则
from app.domains.archival.policy import ARCHIVE_SETTING_DEFAULTS, ArchivePolicy

# 归档仍完整导出 mapper 列 key，只减少每列重复的实例 inspection。
from app.domains.model_support import serialize_loaded_columns

# 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用共享边界 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.utils.bulk，避免在本模块复制其规则
from app.utils.bulk import input_budget

# 复用共享边界 app.utils.file_io，避免在本模块复制其规则
from app.utils.file_io import file_sha256, read_bounded, read_file_bounded

# 复用共享边界 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import AUDIT_RECORD_FIELDS

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.scheduled_tasks.archival")

# 准备 ARCHIVE_SCHEMA_VERSION，作为当前流程的中间状态或输出数据。
ARCHIVE_SCHEMA_VERSION = 2
# 准备 _AUDIT_COPY_FIELDS，作为当前流程的中间状态或输出数据。
_AUDIT_COPY_FIELDS = AUDIT_RECORD_FIELDS


# 业务意图：Counts returned by automatic and manual archive passes.
@dataclass
class ArchiveStats:
    """Counts returned by automatic and manual archive passes."""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool = True
    # 准备 usage_warmed，作为当前流程的中间状态或输出数据。
    usage_warmed: int = 0
    # 准备 usage_cooled，作为当前流程的中间状态或输出数据。
    usage_cooled: int = 0
    # 准备 audit_warmed，作为当前流程的中间状态或输出数据。
    audit_warmed: int = 0
    # 准备 audit_cooled，作为当前流程的中间状态或输出数据。
    audit_cooled: int = 0

    # 业务意图：累加另一次扫描的归档计数。
    def merge(self, other: ArchiveStats) -> None:
        """累加另一次扫描的归档计数。"""

        # 准备 self.usage_warmed，作为当前流程的中间状态或输出数据。
        self.usage_warmed += other.usage_warmed
        # 准备 self.usage_cooled，作为当前流程的中间状态或输出数据。
        self.usage_cooled += other.usage_cooled
        # 准备 self.audit_warmed，作为当前流程的中间状态或输出数据。
        self.audit_warmed += other.audit_warmed
        # 准备 self.audit_cooled，作为当前流程的中间状态或输出数据。
        self.audit_cooled += other.audit_cooled

    # 业务意图：转成可序列化的统计字典。
    def to_dict(self) -> dict[str, Any]:
        """转成可序列化的统计字典。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return asdict(self)


# 业务意图：把归档字段转成确定性 JSON 值。
def _json_value(value: Any) -> Any:
    """把归档字段转成确定性 JSON 值。"""

    # 根据 isinstance(value, dict) 选择对应业务分支。
    if isinstance(value, dict):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {str(key): _json_value(item) for key, item in value.items()}
    # 根据 isinstance(value, (list, tuple)) 选择对应业务分支。
    if isinstance(value, (list, tuple)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [_json_value(item) for item in value]
    # 根据 isinstance(value, datetime) 选择对应业务分支。
    if isinstance(value, datetime):
        # 准备 normalized，作为当前流程的中间状态或输出数据。
        normalized = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalized.astimezone(UTC).isoformat().replace("+00:00", "Z")
    # 根据 isinstance(value, date) 选择对应业务分支。
    if isinstance(value, date):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.isoformat()
    # 根据 isinstance(value, Decimal) 选择对应业务分支。
    if isinstance(value, Decimal):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(value)
    # 根据 isinstance(value, bytes) 选择对应业务分支。
    if isinstance(value, bytes):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"encoding": "hex", "value": value.hex()}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：Serialize every mapped column into deterministic, versioned JSON.
def serialize_model_payload(record: Any, *, record_type: str) -> bytes:
    """Serialize every mapped column into deterministic, versioned JSON.

    字段排序且无空白，便于跨批次对账校验和。
    """

    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "archive_schema_version": ARCHIVE_SCHEMA_VERSION,
        "record_type": record_type,
        # 不套用公开接口的隐藏名单；归档字段、排序和字节编码契约保持原样。
        "record": serialize_loaded_columns(
            record, (column.key for column in inspect(type(record)).columns), serializer=_json_value
        ),
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


# 业务意图：计算 SHA-256 摘要。
def _payload_digest(payload: bytes) -> bytes:
    """计算 SHA-256 摘要。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(payload).digest()


# 业务意图：mtime=0 的 gzip，保证同一载荷压缩结果稳定。
def _compress(payload: bytes) -> bytes:
    """mtime=0 的 gzip，保证同一载荷压缩结果稳定。"""

    # 调用 BytesIO 获取 buffer，供后续业务分支继续处理。
    buffer = io.BytesIO()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with gzip.GzipFile(
        filename="",
        mode="wb",
        compresslevel=6,
        fileobj=buffer,
        mtime=0,
    ) as handle:
        # 调用 write 完成当前阶段的外部交互或状态处理。
        handle.write(payload)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return buffer.getvalue()


# 业务意图：Retain accounting/reversal essentials while moving verbose snapshots.
def _compact_usage_record(
    record: UsageRecord,
    archive: UsageRecordArchive,
    *,
    archived_at: datetime,
) -> None:
    """Retain accounting/reversal essentials while moving verbose snapshots.

    在线行只留账本对账必需字段，完整快照已在温层。
    """

    # 准备 evidence，作为当前流程的中间状态或输出数据。
    evidence = record.evidence_snapshot if isinstance(record.evidence_snapshot, dict) else {}
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope = record.scope_snapshot if isinstance(record.scope_snapshot, dict) else {}
    # 准备 routing，作为当前流程的中间状态或输出数据。
    routing = record.routing_snapshot if isinstance(record.routing_snapshot, dict) else {}
    # 归档必须同时保留事实摘要和治理计费快照，否则热层压缩后无法恢复对账证据。
    if record.fact_payload_hash is None or record.governance_pricing_snapshot is None:
        # 缺少事实摘要或唯一治理计费来源时停止归档，保留热层原始记录。
        raise RuntimeError("usage_archive_runtime_snapshot_invalid")
    # 准备 archive_marker，作为当前流程的中间状态或输出数据。
    archive_marker = {
        "archive_id": archive.id,
        "payload_sha256": archive.payload_sha256.hex(),
        "schema_version": archive.archive_schema_version,
        "storage_tier": "warm",
    }
    # ScopeSnapshot is a small accounting identity used by historical exports,
    # so retain it while removing larger routing, rate, and evidence details.
    record.scope_snapshot = {
        **scope,
        "_archive": archive_marker,
    }
    # 准备 record.routing_snapshot，作为当前流程的中间状态或输出数据。
    record.routing_snapshot = {
        **{
            key: routing[key]
            for key in (
                "pool_id",
                "account_pool_id",
                "routing_policy_id",
                "supply_scope_key",
            )
            if key in routing
        },
        "provider_id": record.provider_id,
        "provider_account_id": record.provider_account_id,
        "requested_model_raw": record.requested_model_raw,
        "requested_collection_id": record.requested_collection_id,
        "served_collection_id": record.served_collection_id,
        # 实际落点随冷热归档保留，禁止根据今天的池成员关系反推历史。
        "collection_version": record.collection_version,
        "target_pool_id": record.target_pool_id,
        "route_target_id": record.route_target_id,
        "account_model_binding_id": record.account_model_binding_id,
        "remote_model_id": record.remote_model_id,
        "valuation_model_id": record.valuation_model_id,
        "_archive": archive_marker,
    }
    # 当前账务只归档治理计费快照，已删除的旧目录费率字段不再参与恢复。
    pricing_field = "governance_pricing_snapshot"
    # 调用 getattr 获取 valuation_snapshot，供后续业务分支继续处理。
    valuation_snapshot = getattr(record, pricing_field)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    setattr(
        record,
        pricing_field,
        {
            "pricing_rule_id": record.quota_eq_pricing_rule_id,
            "catalog_id": record.quota_eq_rate_catalog_id,
            "valuation_formula_version": record.valuation_formula_version,
            "snapshot_hash": hashlib.sha256(
                json.dumps(valuation_snapshot, sort_keys=True, default=str).encode()
            ).hexdigest(),
            "_archive": archive_marker,
        },
    )
    # 准备 record.evidence_snapshot，作为当前流程的中间状态或输出数据。
    record.evidence_snapshot = {
        "accounting_fingerprint": evidence.get("accounting_fingerprint"),
        # 事实哈希已经是 String(64) 十六进制文本，须原样保留以维持对账身份。
        "fact_payload_hash": record.fact_payload_hash,
        "_archive": archive_marker,
    }
    # 准备 record.archive_tier，作为当前流程的中间状态或输出数据。
    record.archive_tier = "warm"
    # 准备 record.archived_at，作为当前流程的中间状态或输出数据。
    record.archived_at = archived_at
    # 准备 record.version，作为当前流程的中间状态或输出数据。
    record.version += 1


# 业务意图：解析全局冷归档根目录，禁止落在公开 uploads 下。
def _archive_root() -> Path:
    """解析全局冷归档根目录，禁止落在公开 uploads 下。"""

    # 调用 strip 获取 configured_root，供后续业务分支继续处理。
    configured_root = str(settings.ARCHIVE_COLD_ROOT or "").strip()
    # 根据 not configured_root 选择对应业务分支。
    if not configured_root:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("archive_root_not_configured")
    # 调用 resolve 获取 root，供后续业务分支继续处理。
    root = Path(configured_root).resolve()
    # 冷根不能指到公开上传目录，避免归档文件被 HTTP 直接取走。
    _reject_public_upload_path(
        root,
        error_code="archive_root_public_directory_forbidden",
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return root


# 业务意图：目标若落在 uploads 下则拒绝，防止冷数据变成可下载文件。
def _reject_public_upload_path(path: Path, *, error_code: str) -> None:
    """目标若落在 uploads 下则拒绝，防止冷数据变成可下载文件。"""

    # 与静态文件挂载使用同一配置，防止自定义上传目录下的冷归档被公开访问。
    public_upload_root = Path(settings.UPLOAD_DIR).resolve()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 relative_to 完成当前阶段的外部交互或状态处理。
        path.relative_to(public_upload_root)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError(error_code)


# 业务意图：Resolve a tenant path below the code-owned global archive root.
def resolve_cold_directory(
    configured_path: str,
    *,
    enterprise_id: int | None,
) -> tuple[Path, Path] | None:
    """Resolve a tenant path below the code-owned global archive root.

    租户路径必须落在代码拥有的全局根下，禁止 ~ 展开。
    """

    # 根据 not configured_path.strip() 选择对应业务分支。
    if not configured_path.strip():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 调用 _archive_root 获取 root，供后续业务分支继续处理。
    root = _archive_root()
    # 调用 Path 获取 supplied，供后续业务分支继续处理。
    supplied = Path(configured_path.strip())
    # 根据 supplied.parts and supplied.parts[0] == '~' 选择对应业务分支。
    if supplied.parts and supplied.parts[0] == "~":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("archive_path_home_expansion_forbidden")
    # 准备 target，作为当前流程的中间状态或输出数据。
    target = supplied.resolve() if supplied.is_absolute() else (root / supplied).resolve()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 relative_to 完成当前阶段的外部交互或状态处理。
        target.relative_to(root)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("archive_path_outside_allowed_root") from exc
    # 准备 tenant_segment，作为当前流程的中间状态或输出数据。
    tenant_segment = "system" if enterprise_id is None else f"enterprise-{enterprise_id}"
    # 调用 resolve 获取 tenant_target，供后续业务分支继续处理。
    tenant_target = (target / tenant_segment).resolve()
    # 调用 _reject_public_upload_path 完成当前阶段的外部交互或状态处理。
    _reject_public_upload_path(
        tenant_target,
        error_code="archive_path_public_directory_forbidden",
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return root, tenant_target


# 业务意图：把记录打成 ndjson 再压缩，并返回内容/文件摘要。
def _cold_content(
    entries: Iterable[tuple[int, bytes, bytes]],
) -> tuple[bytes, bytes, bytes]:
    """把记录打成 ndjson 再压缩，并返回内容/文件摘要。"""

    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines: list[bytes] = []
    # 保存 content_size 的阶段状态，供 _cold_content 后续判断与输出复用
    content_size = 0
    # 遍历 entries，逐项执行当前集合的处理逻辑。
    for record_id, payload, payload_sha256 in entries:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        line = (
            b'{"payload":'
            + payload
            + b',"payload_sha256":"'
            + payload_sha256.hex().encode("ascii")
            + b'","record_id":'
            + str(record_id).encode("ascii")
            + b"}"
        )
        # 推进 content_size 的累计状态，让后续判定包含本轮处理结果
        content_size += len(line) + 1
        # 用 content_size、settings.ARCHIVE_MAX_CONTENT_BYTES 守住此处前置约束，不满足合法路径时立即拒绝继续
        if content_size > settings.ARCHIVE_MAX_CONTENT_BYTES:
            # 终止 _cold_content 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
        # 通过 lines.append 维护 _cold_content 的阶段集合，使后续成员处理基于最新状态
        lines.append(line)
    # 准备 content，作为当前流程的中间状态或输出数据。
    content = b"\n".join(lines) + b"\n"
    # The producer and reader share the same decompressed-size contract.
    if len(content) > settings.ARCHIVE_MAX_CONTENT_BYTES:
        # 终止 _cold_content 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
    # 经 _compress 取得 compressed，供 _cold_content 后续步骤使用
    compressed = _compress(content)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return content, compressed, _payload_digest(compressed)


# 业务意图：Verify gzip integrity, file/content hashes, and every record payload.
def verify_cold_payload(
    stored: bytes,
    *,
    expected_file_sha256: bytes | None = None,
    expected_content_sha256: bytes | None = None,
) -> list[dict[str, Any]]:
    """Verify gzip integrity, file/content hashes, and every record payload.

    校验 gzip、文件/内容哈希以及每条记录载荷。
    """

    # 根据 expected_file_sha256 is not None and _payload_digest(stored) != expected_file_sha… 选择对应业务分支。
    if expected_file_sha256 is not None and _payload_digest(stored) != expected_file_sha256:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_file_checksum_invalid")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 decompress 获取 content，供后续业务分支继续处理。
        with gzip.GzipFile(fileobj=io.BytesIO(stored), mode="rb") as handle:
            # 经 read_bounded 取得 content，供 verify_cold_payload 后续步骤使用
            content = read_bounded(handle, max_bytes=settings.ARCHIVE_MAX_CONTENT_BYTES)
        # Reject cumulative cold input before constructing JSON envelope objects.
        input_budget().charge(len(content))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (EOFError, OSError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_gzip_invalid") from exc
    # 根据 expected_content_sha256 is not None and _payload_digest(content) != expected_cont… 选择对应业务分支。
    if expected_content_sha256 is not None and _payload_digest(content) != expected_content_sha256:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_content_checksum_invalid")
    # 准备 records，作为当前流程的中间状态或输出数据。
    records: list[dict[str, Any]] = []
    # 调用 set 获取 seen_ids，供后续业务分支继续处理。
    seen_ids: set[int] = set()
    # 遍历 content.splitlines()，逐项执行当前集合的处理逻辑。
    for line in content.splitlines():
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 loads 获取 item，供后续业务分支继续处理。
            item = json.loads(line)
            # 调用 int 获取 record_id，供后续业务分支继续处理。
            record_id = int(item["record_id"])
            # 准备 payload，作为当前流程的中间状态或输出数据。
            payload = item["payload"]
            # 调用 fromhex 获取 expected_payload_sha256，供后续业务分支继续处理。
            expected_payload_sha256 = bytes.fromhex(item["payload_sha256"])
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("archive_record_envelope_invalid") from exc
        # 调用 encode 获取 canonical_payload，供后续业务分支继续处理。
        canonical_payload = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        # 根据 _payload_digest(canonical_payload) != expected_payload_sha256 选择对应业务分支。
        if _payload_digest(canonical_payload) != expected_payload_sha256:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("archive_record_checksum_invalid")
        # 根据 not isinstance(payload, dict) or payload.get('record_type') not in {'usage_record… 选择对应业务分支。
        if (
            not isinstance(payload, dict)
            or payload.get("record_type") not in {"usage_record", "audit_log"}
            or not isinstance(payload.get("archive_schema_version"), int)
            or payload["archive_schema_version"] < 1
            or not isinstance(payload.get("record"), dict)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("archive_record_payload_invalid")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 int 获取 payload_record_id，供后续业务分支继续处理。
            payload_record_id = int(payload["record"]["id"])
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (KeyError, TypeError, ValueError) as exc:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("archive_record_payload_invalid") from exc
        # 根据 payload_record_id != record_id 选择对应业务分支。
        if payload_record_id != record_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("archive_record_identity_mismatch")
        # 根据 record_id in seen_ids 选择对应业务分支。
        if record_id in seen_ids:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("archive_record_id_duplicate")
        # 调用 add 完成当前阶段的外部交互或状态处理。
        seen_ids.add(record_id)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        records.append(item)
    # 根据 not records 选择对应业务分支。
    if not records:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_file_empty")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return records


# 业务意图：排他写临时文件、fsync 后原子替换，并回读校验校验和。
def _atomic_write_verified(path: Path, payload: bytes, expected_sha256: bytes) -> None:
    """排他写临时文件、fsync 后原子替换，并回读校验校验和。"""

    # 调用 mkdir 完成当前阶段的外部交互或状态处理。
    path.parent.mkdir(parents=True, exist_ok=True)
    # 同路径已有相同校验和视为幂等成功；内容不同则冲突失败。
    if path.exists():
        # Verify existing files with a fixed block buffer.
        if bytes.fromhex(file_sha256(path)) != expected_sha256:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("archive_file_checksum_conflict")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 调用 with_name 获取 temporary，供后续业务分支继续处理。
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{uuid4().hex}.tmp")
    # 调用 open 获取 descriptor，供后续业务分支继续处理。
    descriptor = os.open(
        temporary,
        os.O_CREAT | os.O_EXCL | os.O_WRONLY,
        0o600,
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with os.fdopen(descriptor, "wb") as handle:
            # 调用 write 完成当前阶段的外部交互或状态处理。
            handle.write(payload)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            handle.flush()
            # 调用 fsync 完成当前阶段的外部交互或状态处理。
            os.fsync(handle.fileno())
        # 调用 replace 完成当前阶段的外部交互或状态处理。
        os.replace(temporary, path)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 调用 unlink 完成当前阶段的外部交互或状态处理。
        temporary.unlink(missing_ok=True)
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # Re-read the completed file without materializing it.
    if bytes.fromhex(file_sha256(path)) != expected_sha256:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_file_verification_failed")


# 业务意图：写入冷文件并校验记录数后，生成幂等 ArchiveManifest。
async def _write_cold_batch(
    *,
    record_type: str,
    enterprise_id: int | None,
    configured_path: str,
    entries: list[tuple[int, datetime, bytes, bytes]],
) -> tuple[ArchiveManifest, str]:
    """写入冷文件并校验记录数后，生成幂等 ArchiveManifest。"""

    # 根据 not entries 选择对应业务分支。
    if not entries:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("archive_cold_batch_empty")
    # 调用 resolve_cold_directory 获取 resolved，供后续业务分支继续处理。
    resolved = resolve_cold_directory(
        configured_path,
        enterprise_id=enterprise_id,
    )
    # 根据 resolved is None 选择对应业务分支。
    if resolved is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("archive_cold_path_not_configured")
    # 准备 (root, target)，作为当前流程的中间状态或输出数据。
    root, target = resolved
    # 调用 sorted 获取 ordered，供后续业务分支继续处理。
    ordered = sorted(entries, key=lambda item: (item[1], item[0]))
    # 调用 _cold_content 获取 (content, compressed, file_sha256)，供后续业务分支继续处理。
    content, compressed, file_sha256 = _cold_content(
        (record_id, payload, payload_sha256) for record_id, _source_at, payload, payload_sha256 in ordered
    )
    # 调用 _payload_digest 获取 content_sha256，供后续业务分支继续处理。
    content_sha256 = _payload_digest(content)
    # 准备 first_id，作为当前流程的中间状态或输出数据。
    first_id = ordered[0][0]
    # 准备 last_id，作为当前流程的中间状态或输出数据。
    last_id = ordered[-1][0]
    # 准备 stem，作为当前流程的中间状态或输出数据。
    stem = f"{record_type}-{ordered[0][1]:%Y%m%dT%H%M%S}-{first_id}-{last_id}-{content_sha256.hex()[:16]}.ndjson.gz"
    # 准备 destination，作为当前流程的中间状态或输出数据。
    destination = target / record_type / f"{ordered[0][1]:%Y/%m}" / stem
    # 调用 to_thread 完成当前阶段的外部交互或状态处理。
    await asyncio.to_thread(
        _atomic_write_verified,
        destination,
        compressed,
        file_sha256,
    )
    # 先校验冷文件完整，再改数据库层级，避免只写了一半。
    # Verify both gzip integrity and record count before database payloads move.
    verified_records = verify_cold_payload(
        await asyncio.to_thread(read_file_bounded, destination, max_bytes=settings.ARCHIVE_MAX_CONTENT_BYTES),
        expected_file_sha256=file_sha256,
        expected_content_sha256=content_sha256,
    )
    # 根据 len(verified_records) != len(ordered) 选择对应业务分支。
    if len(verified_records) != len(ordered):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_record_count_verification_failed")
    # 调用 as_posix 获取 object_key，供后续业务分支继续处理。
    object_key = destination.relative_to(root).as_posix()
    # 调用 str 获取 manifest_id，供后续业务分支继续处理。
    manifest_id = str(
        uuid5(
            NAMESPACE_URL,
            f"bustoken:{record_type}:{enterprise_id}:{content_sha256.hex()}",
        )
    )
    # 调用 ArchiveManifest 获取 manifest，供后续业务分支继续处理。
    manifest = ArchiveManifest(
        id=manifest_id,
        enterprise_id=enterprise_id,
        record_type=record_type,
        storage_backend="filesystem",
        object_key=object_key,
        object_key_hash=_payload_digest(object_key.encode("utf-8")),
        file_sha256=file_sha256,
        content_sha256=content_sha256,
        record_count=len(ordered),
        first_record_id=first_id,
        last_record_id=last_id,
        source_started_at=ordered[0][1],
        source_ended_at=ordered[-1][1],
        payload_bytes=len(content),
        stored_bytes=len(compressed),
        status="completed",
        completed_at=_now(),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return manifest, object_key


# 业务意图：已存在的清单必须与本次候选完全一致，否则视为冲突。
def _assert_manifest_matches(
    existing: ArchiveManifest,
    candidate: ArchiveManifest,
) -> None:
    """已存在的清单必须与本次候选完全一致，否则视为冲突。"""

    # 准备 fields，作为当前流程的中间状态或输出数据。
    fields = (
        "enterprise_id",
        "record_type",
        "storage_backend",
        "object_key",
        "object_key_hash",
        "file_sha256",
        "content_sha256",
        "record_count",
        "first_record_id",
        "last_record_id",
        "source_started_at",
        "source_ended_at",
        "payload_bytes",
        "stored_bytes",
        "status",
    )
    # 根据 any((getattr(existing, field) != getattr(candidate, field) for field in fields)) 选择对应业务分支。
    if any(getattr(existing, field) != getattr(candidate, field) for field in fields):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("archive_manifest_conflict")


# 业务意图：把用量索引上的 _archive 标记从 warm 改成 cold。
async def _mark_usage_records_cold(
    session: AsyncSession,
    *,
    archives: Sequence[UsageRecordArchive],
    manifest_id: str,
) -> None:
    """把用量索引上的 _archive 标记从 warm 改成 cold。"""

    # 准备 archives_by_record，作为当前流程的中间状态或输出数据。
    archives_by_record = {archive.usage_record_id: archive for archive in archives}
    # 调用 all 获取 records，供后续业务分支继续处理。
    records = (
        (
            await session.execute(
                select(UsageRecord).where(UsageRecord.id.in_(list(archives_by_record))).with_for_update()
            )
        )
        .scalars()
        .all()
    )
    # 根据 len(records) != len(archives_by_record) 选择对应业务分支。
    if len(records) != len(archives_by_record):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("cold_usage_record_index_missing")
    # 遍历 records，逐项执行当前集合的处理逻辑。
    for record in records:
        # 准备 archive，作为当前流程的中间状态或输出数据。
        archive = archives_by_record[record.id]
        # 准备 fields，作为当前流程的中间状态或输出数据。
        fields = [
            "scope_snapshot",
            "routing_snapshot",
            "evidence_snapshot",
        ]
        # 调用 append 完成当前阶段的外部交互或状态处理。
        fields.append("governance_pricing_snapshot")
        # 遍历 fields，逐项执行当前集合的处理逻辑。
        for field in fields:
            # 调用 getattr 获取 snapshot，供后续业务分支继续处理。
            snapshot = getattr(record, field)
            # 根据 not isinstance(snapshot, dict) 选择对应业务分支。
            if not isinstance(snapshot, dict):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("usage_archive_marker_missing")
            # 调用 get 获取 marker，供后续业务分支继续处理。
            marker = snapshot.get("_archive")
            # 根据 not isinstance(marker, dict) or marker.get('archive_id') != archive.id 选择对应业务分支。
            if not isinstance(marker, dict) or marker.get("archive_id") != archive.id:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("usage_archive_marker_mismatch")
            # 调用 dict 获取 updated_snapshot，供后续业务分支继续处理。
            updated_snapshot = dict(snapshot)
            # 调用 dict 获取 updated_marker，供后续业务分支继续处理。
            updated_marker = dict(marker)
            # 准备 updated_marker['storage_tier']，作为当前流程的中间状态或输出数据。
            updated_marker["storage_tier"] = "cold"
            # 准备 updated_marker['manifest_id']，作为当前流程的中间状态或输出数据。
            updated_marker["manifest_id"] = manifest_id
            # 准备 updated_snapshot['_archive']，作为当前流程的中间状态或输出数据。
            updated_snapshot["_archive"] = updated_marker
            # 调用 setattr 完成当前阶段的外部交互或状态处理。
            setattr(record, field, updated_snapshot)
        # 准备 record.archive_tier，作为当前流程的中间状态或输出数据。
        record.archive_tier = "cold"
        # 准备 record.version，作为当前流程的中间状态或输出数据。
        record.version += 1


# 业务意图：热层过期用量压进温层归档，并压缩在线快照。
async def _warm_usage_records(
    session: AsyncSession,
    *,
    enterprise_id: int,
    cutoff: datetime,
    batch_size: int,
    now: datetime,
) -> int:
    """热层过期用量压进温层归档，并压缩在线快照。"""

    # 调用 all 获取 records，供后续业务分支继续处理。
    records = (
        (
            await session.execute(
                select(UsageRecord)
                .where(
                    UsageRecord.enterprise_id == enterprise_id,
                    UsageRecord.archive_tier == "hot",
                    # accounted_at 早于热层保留期才迁温；skip_locked 让并发 worker 各拿各的。
                    UsageRecord.accounted_at < cutoff,
                )
                .order_by(UsageRecord.accounted_at, UsageRecord.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    # 根据 not records 选择对应业务分支。
    if not records:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0
    # 准备 pairs，作为当前流程的中间状态或输出数据。
    pairs: list[tuple[UsageRecord, UsageRecordArchive]] = []
    # 遍历 records，逐项执行当前集合的处理逻辑。
    for record in records:
        # 调用 serialize_model_payload 获取 payload，供后续业务分支继续处理。
        payload = serialize_model_payload(record, record_type="usage_record")
        # 调用 _compress 获取 compressed，供后续业务分支继续处理。
        compressed = _compress(payload)
        # 调用 UsageRecordArchive 获取 archive，供后续业务分支继续处理。
        archive = UsageRecordArchive(
            enterprise_id=enterprise_id,
            usage_record_id=record.id,
            source_accounted_at=record.accounted_at,
            storage_tier="warm",
            archive_schema_version=ARCHIVE_SCHEMA_VERSION,
            compressed_payload=compressed,
            payload_sha256=_payload_digest(payload),
            payload_bytes=len(payload),
            stored_bytes=len(compressed),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(archive)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        pairs.append((record, archive))
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 遍历 pairs，逐项执行当前集合的处理逻辑。
    for record, archive in pairs:
        # 调用 _compact_usage_record 完成当前阶段的外部交互或状态处理。
        _compact_usage_record(record, archive, archived_at=now)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(records)


# 业务意图：温层过期用量落到冷文件，成功后再清空压缩载荷。
async def _cool_usage_records(
    session: AsyncSession,
    *,
    enterprise_id: int,
    cutoff: datetime,
    batch_size: int,
    configured_path: str,
    now: datetime,
) -> int:
    """温层过期用量落到冷文件，成功后再清空压缩载荷。"""

    # 调用 all 获取 archives，供后续业务分支继续处理。
    archives = (
        (
            await session.execute(
                select(UsageRecordArchive)
                .where(
                    UsageRecordArchive.enterprise_id == enterprise_id,
                    UsageRecordArchive.storage_tier == "warm",
                    UsageRecordArchive.source_accounted_at < cutoff,
                )
                .order_by(
                    UsageRecordArchive.source_accounted_at,
                    UsageRecordArchive.id,
                )
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    # 根据 not archives 选择对应业务分支。
    if not archives:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0
    # 准备 entries，作为当前流程的中间状态或输出数据。
    entries: list[tuple[int, datetime, bytes, bytes]] = []
    # 遍历 archives，逐项执行当前集合的处理逻辑。
    for archive in archives:
        # 根据 archive.compressed_payload is None 选择对应业务分支。
        if archive.compressed_payload is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("warm_usage_archive_payload_missing")
        # 调用 decompress 获取 payload，供后续业务分支继续处理。
        payload = gzip.decompress(archive.compressed_payload)
        # 根据 _payload_digest(payload) != archive.payload_sha256 选择对应业务分支。
        if _payload_digest(payload) != archive.payload_sha256:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("warm_usage_archive_checksum_invalid")
        # 调用 append 完成当前阶段的外部交互或状态处理。
        entries.append(
            (
                archive.usage_record_id,
                archive.source_accounted_at,
                payload,
                archive.payload_sha256,
            )
        )
    # 调用 _write_cold_batch 获取 (manifest, _object_key)，供后续业务分支继续处理。
    manifest, _object_key = await _write_cold_batch(
        record_type="usage_record",
        enterprise_id=enterprise_id,
        configured_path=configured_path,
        entries=entries,
    )
    # 调用 get 获取 existing_manifest，供后续业务分支继续处理。
    existing_manifest = await session.get(ArchiveManifest, manifest.id)
    # 根据 existing_manifest is None 选择对应业务分支。
    if existing_manifest is None:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(manifest)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 _assert_manifest_matches 完成当前阶段的外部交互或状态处理。
        _assert_manifest_matches(existing_manifest, manifest)
        # 准备 manifest，作为当前流程的中间状态或输出数据。
        manifest = existing_manifest
    # 遍历 archives，逐项执行当前集合的处理逻辑。
    for archive in archives:
        # 准备 archive.storage_tier，作为当前流程的中间状态或输出数据。
        archive.storage_tier = "cold"
        # 冷文件与清单落稳后才丢掉温层压缩载荷。
        archive.compressed_payload = None
        # 准备 archive.manifest_id，作为当前流程的中间状态或输出数据。
        archive.manifest_id = manifest.id
        # 准备 archive.cold_exported_at，作为当前流程的中间状态或输出数据。
        archive.cold_exported_at = now
    # 调用 _mark_usage_records_cold 完成当前阶段的外部交互或状态处理。
    await _mark_usage_records_cold(
        session,
        archives=archives,
        manifest_id=manifest.id,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(archives)


# 业务意图：过期审计日志拷到归档表后从热表删除。
async def _warm_audit_logs(
    session: AsyncSession,
    *,
    enterprise_id: int | None,
    cutoff: datetime,
    batch_size: int,
    now: datetime,
) -> int:
    """过期审计日志拷到归档表后从热表删除。"""

    # 准备 enterprise_filter，作为当前流程的中间状态或输出数据。
    enterprise_filter = (
        AuditLog.enterprise_id.is_(None) if enterprise_id is None else AuditLog.enterprise_id == enterprise_id
    )
    # 调用 all 获取 records，供后续业务分支继续处理。
    records = (
        (
            await session.execute(
                select(AuditLog)
                .where(
                    enterprise_filter,
                    AuditLog.created_at < cutoff,
                )
                .order_by(AuditLog.created_at, AuditLog.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    # 根据 not records 选择对应业务分支。
    if not records:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0
    # 准备 archives，作为当前流程的中间状态或输出数据。
    archives = [
        AuditLogArchive(
            **{field: getattr(record, field) for field in _AUDIT_COPY_FIELDS},
            archive_date=now,
            storage_tier="warm",
        )
        for record in records
    ]
    # 调用 add_all 完成当前阶段的外部交互或状态处理。
    session.add_all(archives)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 审计热表删除发生在归档行 flush 之后，失败可重跑。
    await session.execute(delete(AuditLog).where(AuditLog.id.in_([record.id for record in records])))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(records)


# 业务意图：温层审计落到冷文件，并清空明细字段只留检索索引。
async def _cool_audit_logs(
    session: AsyncSession,
    *,
    enterprise_id: int | None,
    cutoff: datetime,
    batch_size: int,
    configured_path: str,
    now: datetime,
) -> int:
    """温层审计落到冷文件，并清空明细字段只留检索索引。"""

    # 准备 enterprise_filter，作为当前流程的中间状态或输出数据。
    enterprise_filter = (
        AuditLogArchive.enterprise_id.is_(None)
        if enterprise_id is None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else AuditLogArchive.enterprise_id == enterprise_id
    )
    # 调用 all 获取 records，供后续业务分支继续处理。
    records = (
        (
            await session.execute(
                select(AuditLogArchive)
                .where(
                    enterprise_filter,
                    AuditLogArchive.storage_tier == "warm",
                    AuditLogArchive.created_at < cutoff,
                )
                .order_by(AuditLogArchive.created_at, AuditLogArchive.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    # 根据 not records 选择对应业务分支。
    if not records:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0
    # 准备 entries，作为当前流程的中间状态或输出数据。
    entries: list[tuple[int, datetime, bytes, bytes]] = []
    # 准备 payloads，作为当前流程的中间状态或输出数据。
    payloads: dict[int, bytes] = {}
    # 遍历 records，逐项执行当前集合的处理逻辑。
    for record in records:
        # 调用 serialize_model_payload 获取 payload，供后续业务分支继续处理。
        payload = serialize_model_payload(record, record_type="audit_log")
        # 调用 _payload_digest 获取 digest，供后续业务分支继续处理。
        digest = _payload_digest(payload)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        # 归档查询只选中已有创建时间的记录，冻结载荷需要该排序边界。
        assert record.created_at is not None
        # 通过 entries.append 维护 _cool_audit_logs 的阶段集合，使后续成员处理基于最新状态
        entries.append((record.id, record.created_at, payload, digest))
        # 准备 payloads[record.id]，作为当前流程的中间状态或输出数据。
        payloads[record.id] = digest
    # 调用 _write_cold_batch 获取 (manifest, _object_key)，供后续业务分支继续处理。
    manifest, _object_key = await _write_cold_batch(
        record_type="audit_log",
        enterprise_id=enterprise_id,
        configured_path=configured_path,
        entries=entries,
    )
    # 调用 get 获取 existing_manifest，供后续业务分支继续处理。
    existing_manifest = await session.get(ArchiveManifest, manifest.id)
    # 根据 existing_manifest is None 选择对应业务分支。
    if existing_manifest is None:
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(manifest)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 _assert_manifest_matches 完成当前阶段的外部交互或状态处理。
        _assert_manifest_matches(existing_manifest, manifest)
        # 准备 manifest，作为当前流程的中间状态或输出数据。
        manifest = existing_manifest
    # 遍历 records，逐项执行当前集合的处理逻辑。
    for record in records:
        # 准备 record.detail，作为当前流程的中间状态或输出数据。
        record.detail = None
        # 准备 record.ip_address，作为当前流程的中间状态或输出数据。
        record.ip_address = None
        # 准备 record.user_agent，作为当前流程的中间状态或输出数据。
        record.user_agent = None
        # 准备 record.action_detail，作为当前流程的中间状态或输出数据。
        record.action_detail = None
        # 准备 record.comment，作为当前流程的中间状态或输出数据。
        record.comment = None
        # 准备 record.storage_tier，作为当前流程的中间状态或输出数据。
        record.storage_tier = "cold"
        # 准备 record.manifest_id，作为当前流程的中间状态或输出数据。
        record.manifest_id = manifest.id
        # 准备 record.payload_sha256，作为当前流程的中间状态或输出数据。
        record.payload_sha256 = payloads[record.id]
        # 准备 record.cold_exported_at，作为当前流程的中间状态或输出数据。
        record.cold_exported_at = now
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(records)


# 业务意图：在独立会话中执行一步并提交。
async def _run_step(step: Callable[..., Awaitable[int]], **kwargs) -> int:
    """在独立会话中执行一步并提交。"""

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 step 获取 count，供后续业务分支继续处理。
        count = await step(session, **kwargs)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return count


# 业务意图：按批次重复直到不足一批或达到上限。
async def _run_repeated_step(
    step,
    *,
    max_batches: int,
    **kwargs,
) -> int:
    """按批次重复直到不足一批或达到上限。"""

    # 准备 total，作为当前流程的中间状态或输出数据。
    total = 0
    # 调用 int 获取 batch_size，供后续业务分支继续处理。
    batch_size = int(kwargs["batch_size"])
    # 遍历 range(max(1, max_batches))，逐项执行当前集合的处理逻辑。
    for _batch_number in range(max(1, max_batches)):
        # 调用 _run_step 获取 count，供后续业务分支继续处理。
        count = await _run_step(step, **kwargs)
        # 准备 total，作为当前流程的中间状态或输出数据。
        total += count
        # 根据 count < batch_size 选择对应业务分支。
        if count < batch_size:
            # 根据当前条件调整循环控制流。
            break
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(0)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return total


# 业务意图：Run one bounded lifecycle pass for one enterprise.
async def run_archive_for_enterprise(
    enterprise_id: int,
    *,
    now: datetime | None = None,
    max_batches: int = 1,
) -> ArchiveStats:
    """Run one bounded lifecycle pass for one enterprise.

    单企业有界扫描：先热转温，配置了冷路径再温转冷。
    """

    # 准备 current，作为当前流程的中间状态或输出数据。
    current = now or _now()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 get 获取 enterprise，供后续业务分支继续处理。
        enterprise = await session.get(Enterprise, enterprise_id)
        # 根据 enterprise is None 选择对应业务分支。
        if enterprise is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("enterprise_not_found")
        # 调用 from_config 获取 policy，供后续业务分支继续处理。
        policy = ArchivePolicy.from_config(enterprise.config if isinstance(enterprise.config, dict) else None)
    # 调用 validate 完成当前阶段的外部交互或状态处理。
    policy.validate()
    # 调用 ArchiveStats 获取 stats，供后续业务分支继续处理。
    stats = ArchiveStats(enterprise_id=enterprise_id, enabled=policy.enabled)
    # 根据 not policy.enabled 选择对应业务分支。
    if not policy.enabled:
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result(
            "skipped",
            entity="archive_enterprise",
            identifiers={"enterprise_id": enterprise_id},
            reason_code="archive_disabled",
            routine=True,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return stats
    # 调用 max 获取 batch_size，供后续业务分支继续处理。
    batch_size = max(1, int(settings.ARCHIVE_BATCH_SIZE))
    # 调用 _run_repeated_step 获取 stats.usage_warmed，供后续业务分支继续处理。
    stats.usage_warmed = await _run_repeated_step(
        _warm_usage_records,
        max_batches=max_batches,
        enterprise_id=enterprise_id,
        cutoff=current - timedelta(days=policy.usage_hot_days),
        batch_size=batch_size,
        now=current,
    )
    # 调用 _run_repeated_step 获取 stats.audit_warmed，供后续业务分支继续处理。
    stats.audit_warmed = await _run_repeated_step(
        _warm_audit_logs,
        max_batches=max_batches,
        enterprise_id=enterprise_id,
        cutoff=current - timedelta(days=policy.audit_hot_days),
        batch_size=batch_size,
        now=current,
    )
    # 根据 policy.cold_export_path 选择对应业务分支。
    if policy.cold_export_path:
        # 调用 _run_repeated_step 获取 stats.usage_cooled，供后续业务分支继续处理。
        stats.usage_cooled = await _run_repeated_step(
            _cool_usage_records,
            max_batches=max_batches,
            enterprise_id=enterprise_id,
            cutoff=current - timedelta(days=policy.usage_warm_days),
            batch_size=batch_size,
            configured_path=policy.cold_export_path,
            now=current,
        )
        # 调用 _run_repeated_step 获取 stats.audit_cooled，供后续业务分支继续处理。
        stats.audit_cooled = await _run_repeated_step(
            _cool_audit_logs,
            max_batches=max_batches,
            enterprise_id=enterprise_id,
            cutoff=current - timedelta(days=policy.audit_warm_days),
            batch_size=batch_size,
            configured_path=policy.cold_export_path,
            now=current,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return stats


# 业务意图：系统级无企业审计只做温层，不自动冷导出。
async def _run_system_audit_archive(
    *,
    now: datetime,
    max_batches: int,
) -> ArchiveStats:
    """系统级无企业审计只做温层，不自动冷导出。"""

    # 调用 from_config 获取 policy，供后续业务分支继续处理。
    policy = ArchivePolicy.from_config(ARCHIVE_SETTING_DEFAULTS)
    # 调用 ArchiveStats 获取 stats，供后续业务分支继续处理。
    stats = ArchiveStats(enterprise_id=None, enabled=True)
    # 调用 _run_repeated_step 获取 stats.audit_warmed，供后续业务分支继续处理。
    stats.audit_warmed = await _run_repeated_step(
        _warm_audit_logs,
        max_batches=max_batches,
        enterprise_id=None,
        cutoff=now - timedelta(days=policy.audit_hot_days),
        batch_size=max(1, int(settings.ARCHIVE_BATCH_SIZE)),
        now=now,
    )
    # 没有企业拥有的冷路径时，系统审计不会自动出冷。
    # System-level cold export is intentionally disabled without an explicit,
    # enterprise-owned destination.
    return stats


# 业务意图：Run bounded passes, isolating failures between enterprises.
async def run_archive_pass(
    *,
    enterprise_id: int | None = None,
    now: datetime | None = None,
) -> list[ArchiveStats]:
    """Run bounded passes, isolating failures between enterprises.

    企业间隔离失败；未指定企业时再补一次系统审计温层。
    """

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 准备 current，作为当前流程的中间状态或输出数据。
    current = now or _now()
    # 根据 enterprise_id is not None 选择对应业务分支。
    if enterprise_id is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [await run_archive_for_enterprise(enterprise_id, now=current)]
    # 调用 max 获取 max_batches，供后续业务分支继续处理。
    max_batches = max(1, int(settings.ARCHIVE_MAX_BATCHES_PER_PASS))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 all 获取 enterprise_ids，供后续业务分支继续处理。
        enterprise_ids = (await session.execute(select(Enterprise.id).order_by(Enterprise.id))).scalars().all()
    # 准备 results，作为当前流程的中间状态或输出数据。
    results: list[ArchiveStats] = []
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(claimed=len(enterprise_ids) + 1)
    # 遍历 enterprise_ids，逐项执行当前集合的处理逻辑。
    for current_enterprise_id in enterprise_ids:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            results.append(
                await run_archive_for_enterprise(
                    current_enterprise_id,
                    now=current,
                    max_batches=max_batches,
                )
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
            record_pass_counts(failed=1)
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="archive_enterprise",
                identifiers={"enterprise_id": current_enterprise_id},
                error=exc,
            )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        results.append(
            await _run_system_audit_archive(
                now=current,
                max_batches=max_batches,
            )
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except asyncio.CancelledError:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
        record_pass_counts(failed=1)
        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
        log_item_result(
            "failed",
            entity="archive_system_audit",
            identifiers={"scope": "system"},
            error=exc,
        )
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(
        succeeded=sum(int(item.enabled) for item in results),
        skipped=sum(int(not item.enabled) for item in results),
        details={
            name: sum(getattr(item, name) for item in results)
            for name in ("usage_warmed", "usage_cooled", "audit_warmed", "audit_cooled")
        },
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return results


# 业务意图：Continuously execute V2 archival without blocking application startup.
async def archive_lifecycle_loop() -> None:
    """Continuously execute V2 archival without blocking application startup.

    后台循环执行归档，启动阶段不阻塞应用。
    """

    # 调用 max 获取 interval，供后续业务分支继续处理。
    interval = max(60, int(settings.ARCHIVE_INTERVAL_SECONDS))
    # 持续处理当前状态，直到业务退出条件成立。
    while True:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 run_archive_pass 获取 results，供后续业务分支继续处理。
            results = await run_archive_pass()
            # 调用 ArchiveStats 获取 totals，供后续业务分支继续处理。
            totals = ArchiveStats(enterprise_id=None)
            # 遍历 results，逐项执行当前集合的处理逻辑。
            for result in results:
                # 调用 merge 完成当前阶段的外部交互或状态处理。
                totals.merge(result)
            # 调用 info 完成当前阶段的外部交互或状态处理。
            logger.info("archive pass completed: %s", totals.to_dict())
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 调用 exception 完成当前阶段的外部交互或状态处理。
            logger.exception("archive lifecycle pass failed")
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(interval)
