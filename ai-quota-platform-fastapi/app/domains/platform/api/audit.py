"""Read and export APIs for the platform audit trail.

平台审计日志的查询与导出 HTTP 接口。

热数据保留在 `audit_logs`（90 天内）；温/冷数据在 `audit_logs_archive`（90 天至 1 年为温、1 年以上为冷）。
默认只查热库；`include_archived=true` 时才联合归档表。
返回字段包括操作者、动作码、目标、IP、哈希链和存储分层等；本模块为只读，不写 AuditService。
"""

# 模块说明：实现 audit 的职责、边界和可观察行为。

# 装配 AsyncGenerator 依赖，使 audit 使用标准接口完成其职责
from collections.abc import AsyncGenerator

# 装配 datetime 依赖，使 audit 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 audit 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import DateTime, String, cast, func, literal, select, union_all

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user
from app.core.log_safety import redact_value

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import success

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.domains.export_delivery import export_size

# 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用共享边界 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# Normalize offsets before comparing with UTC database columns or exporting instants.
from app.domains.platform.services.audit_visibility import audit_conditions as _conditions

# 复用共享边界 app.utils.bulk，避免在本模块复制其规则
from app.utils.bulk import BulkExportResponse, query_pages, read_snapshot

# 复用共享边界 app.utils.record_export，避免在本模块复制其规则
from app.utils.record_export import RecordEncoder

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["审计日志"])


# 业务意图：按角色和查询参数组装审计日志过滤条件。
def _projection(model, conditions, *, archived: bool):
    """把热库或归档表投影成统一的审计字段。

    归档行补齐 `archive_date`/`storage_tier`/`manifest_id`；热库行固定为 hot，
    并外键关联用户名与企业名供列表展示。

    Args:
        model: 热库或归档模型。
        conditions: 已按权限和筛选组装好的条件。
        archived: 是否来自归档表。

    Returns:
        可与对端表 UNION 的 SELECT 语句。
    """
    # 准备 archive_date，作为当前流程的中间状态或输出数据。
    archive_date = model.archive_date if archived else cast(literal(None), DateTime)
    # 准备 storage_tier，作为当前流程的中间状态或输出数据。
    storage_tier = model.storage_tier if archived else literal("hot")
    # 准备 manifest_id，作为当前流程的中间状态或输出数据。
    manifest_id = model.manifest_id if archived else cast(literal(None), String(36))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        select(
            model.id.label("id"),
            model.user_id.label("user_id"),
            User.username.label("username"),
            model.action.label("action"),
            model.target_type.label("target_type"),
            model.target_id.label("target_id"),
            model.detail.label("detail"),
            model.ip_address.label("ip_address"),
            model.user_agent.label("user_agent"),
            model.response_status.label("response_status"),
            model.response_time_ms.label("response_time_ms"),
            model.trace_id.label("trace_id"),
            model.enterprise_id.label("enterprise_id"),
            Enterprise.name.label("enterprise_name"),
            model.created_at.label("created_at"),
            model.is_privileged.label("is_privileged"),
            model.resource_type.label("resource_type"),
            model.resource_id.label("resource_id"),
            model.action_detail.label("action_detail"),
            model.comment.label("comment"),
            model.prev_hash.label("prev_hash"),
            model.log_hash.label("log_hash"),
            model.canonicalization_version.label("canonicalization_version"),
            archive_date.label("archive_date"),
            storage_tier.label("storage_tier"),
            manifest_id.label("manifest_id"),
            literal(archived).label("is_archived"),
        )
        .select_from(model)
        .outerjoin(User, model.user_id == User.id)
        .outerjoin(Enterprise, model.enterprise_id == Enterprise.id)
        .where(*conditions)
    )


# 业务意图：组装热库查询，必要时再联合归档表。
def _audit_query(active_conditions, archived_conditions=None):
    """组装热库查询，必要时再联合归档表。

    Args:
        active_conditions: 热库过滤条件。
        archived_conditions: 归档表条件；None 表示不查历史分层。

    Returns:
        名为 `audit_entries` 的子查询。
    """
    # 调用 _projection 获取 active，供后续业务分支继续处理。
    active = _projection(AuditLog, active_conditions, archived=False)
    # 根据 archived_conditions is None 选择对应业务分支。
    if archived_conditions is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return active.subquery("audit_entries")
    # 调用 _projection 获取 archived，供后续业务分支继续处理。
    archived = _projection(AuditLogArchive, archived_conditions, archived=True)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return union_all(active, archived).subquery("audit_entries")


# 业务意图：将查询行转成 API 可序列化的字典。
def _serialize_record(row) -> dict[str, Any]:
    """将查询行转成 API 可序列化的字典。

    Args:
        row: mapping 行。

    Returns:
        日期字段已转 ISO 字符串的记录。
    """
    # 调用 dict 获取 record，供后续业务分支继续处理。
    record = dict(row)
    for name in ("detail", "action_detail", "comment"):
        if name in record:
            record[name] = redact_value(record[name])
    for field in ("created_at", "archive_date"):
        # CSV omits archive_date; only serialize date fields present in this projection.
        if record.get(field) is not None:
            # 调用 isoformat 获取 record[field]，供后续业务分支继续处理。
            # Explicit UTC prevents the browser from treating stored UTC as local wall time.
            record[field] = json_value(record[field])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return record


# 业务意图：分页查询平台审计日志。
@router.get("/audit/logs")
async def list_audit_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    user_id: int | None = Query(None, gt=0),
    action: str = Query(""),
    resource_type: str = Query(""),
    is_privileged: bool | None = Query(None),
    enterprise_id: int | None = Query(None, gt=0),
    start_date: AwareDatetime | None = Query(None),
    end_date: AwareDatetime | None = Query(None),
    include_archived: bool = Query(False),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """分页查询平台审计日志。

    业务用途：按角色范围查看操作追溯，可按人、动作、资源、特权标志和日期过滤。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.list_audit_logs`；行级可见范围见 `_conditions`。
    记录字段：用户、动作码、目标、详情、IP/UA、响应、trace、企业、特权标志、资源、哈希链、归档分层。
    保留期限：热 90 天、温 90 天至 1 年、冷 1 年+；默认不含归档。
    本接口不写 AuditService 审计日志。

    Args:
        page: 页码，从 1 开始，默认 1。
        per_page: 每页条数，默认 20，上限 100。
        user_id: 按操作者过滤，默认 None。
        action: 审计动作码，默认空字符串表示不过滤。
        resource_type: 资源类型，默认空字符串表示不过滤。
        is_privileged: 特权操作过滤，默认 None 表示不过滤。
        enterprise_id: 仅管理员可用的企业过滤，默认 None。
        start_date: 含时区的起始时刻，默认不限制。
        end_date: 含时区的截止时刻，含边界，默认不限制。
        include_archived: 是否含温/冷归档，默认 False。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        含 logs/total/page/per_page 的成功响应。
    """
    # 调用 dict 获取 filters，供后续业务分支继续处理。
    filters = dict(
        user=current_user,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        is_privileged=is_privileged,
        enterprise_id=enterprise_id,
        start_date=start_date,
        end_date=end_date,
    )
    # 调用 _conditions 获取 active_conditions，供后续业务分支继续处理。
    active_conditions = _conditions(model=AuditLog, **filters)
    # 准备 archived_conditions，作为当前流程的中间状态或输出数据。
    archived_conditions = _conditions(model=AuditLogArchive, **filters) if include_archived else None
    # 调用 _audit_query 获取 audit_entries，供后续业务分支继续处理。
    audit_entries = _audit_query(active_conditions, archived_conditions)
    # 准备 total，作为当前流程的中间状态或输出数据。
    total = await db.scalar(select(func.count()).select_from(audit_entries)) or 0
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(audit_entries)
                .order_by(
                    audit_entries.c.created_at.desc(), audit_entries.c.id.desc(), audit_entries.c.is_archived.desc()
                )
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .mappings()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            "logs": [_serialize_record(row) for row in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
        }
    )


# 业务意图：导出当前权限范围内的审计日志。
@router.get("/audit-logs/export", responses={202: {"description": "ZIP email export queued"}})
async def export_audit_logs(
    request: Request,
    format: str = Query("csv", pattern="^(csv|json)$"),
    user_id: int | None = Query(None, gt=0),
    action: str = Query(""),
    resource_type: str = Query(""),
    is_privileged: bool | None = Query(None),
    enterprise_id: int | None = Query(None, gt=0),
    start_date: AwareDatetime | None = Query(None),
    end_date: AwareDatetime | None = Query(None),
    include_archived: bool = Query(False),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """导出当前权限范围内的审计日志。

    业务用途：导出 CSV 或 JSON，超过 100000 条时排队发送压缩邮件。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.export_audit_logs`；行级范围与列表接口相同。
    CSV 仅导出 id/storage_tier/manifest_id/username/action/target_type/target_id/ip_address/created_at；
    JSON 导出完整投影字段。
    本接口不写 AuditService 审计日志。

    Args:
        format: 导出格式，仅允许 csv/json，默认 csv。
        user_id: 按操作者过滤，默认 None。
        action: 审计动作码，默认空字符串表示不过滤。
        start_date: 含时区的起始时刻，默认不限制。
        end_date: 含时区的截止时刻，含边界，默认不限制。
        include_archived: 是否含归档，默认 False。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        带下载头的流式响应。
    """
    # 调用 dict 获取 filters，供后续业务分支继续处理。
    filters = dict(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        is_privileged=is_privileged,
        enterprise_id=enterprise_id,
        start_date=start_date,
        end_date=end_date,
        include_archived=include_archived,
        format=format,
    )
    if db.bind is None:
        raise RuntimeError("audit export requires a bound database")
    return BulkExportResponse(
        request,
        lambda: audit_file_chunks(db.bind, current_user, filters),
        filename=f"audit-logs.{format}",
        media_type="application/json" if format == "json" else "text/csv",
    )


async def audit_file_chunks(
    bind, current_user: User, params: dict, *, mail: dict | None = None
) -> AsyncGenerator[bytes, None]:
    """Build the same filtered hot/archive cursor for both downloads and queued mail."""
    filters = dict(params)
    include_archived = filters.pop("include_archived")
    format = filters.pop("format")
    for key in ("start_date", "end_date"):
        if isinstance(filters.get(key), str):
            filters[key] = datetime.fromisoformat(filters[key])
    filters["user"] = current_user
    active_conditions = _conditions(model=AuditLog, **filters)
    # 准备 archived_conditions，作为当前流程的中间状态或输出数据。
    archived_conditions = _conditions(model=AuditLogArchive, **filters) if include_archived else None
    # 调用 _audit_query 获取 audit_entries，供后续业务分支继续处理。
    audit_entries = _audit_query(active_conditions, archived_conditions)
    # CSV projects only its public columns; JSON retains the complete existing field set.
    fields = (
        "id",
        "storage_tier",
        "manifest_id",
        "username",
        "action",
        "target_type",
        "target_id",
        "ip_address",
        "created_at",
    )
    # 保存 selected 的阶段状态，供 export_audit_logs 后续判断与输出复用
    selected = (
        list(audit_entries.c) if format == "json" else [audit_entries.c[name] for name in (*fields, "is_archived")]
    )
    # 经 select 取得 statement，供 export_audit_logs 后续步骤使用
    statement = select(*selected)
    owner = filters["enterprise_id"] if current_user.is_admin() else current_user.enterprise_id
    intent = dict(user=current_user, enterprise_id=owner, kind="audit", filters=params, filename=f"audit-logs.{format}")
    if mail is not None:
        statement = statement.where(audit_entries.c.id <= mail["max_id"])
    async with read_snapshot(bind) as session:
        total = await export_size(session, statement, audit_entries.c.id, intent=intent, mail=mail)
        encoder = RecordEncoder(fields, format=format, bom=True)
        yield encoder.header()
        async for page in query_pages(
            session,
            statement,
            keys=[audit_entries.c.created_at, audit_entries.c.id, audit_entries.c.is_archived],
            total=total,
            descending=True,
            mappings=True,
        ):
            yield encoder.page(_serialize_record(row) for row in page)
        yield encoder.footer()
