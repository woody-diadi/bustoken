"""Usage-specific fields and cost redaction on the shared bulk export framework."""

# Domain code owns field selection; shared helpers own resource limits and snapshot lifetime.
from __future__ import annotations

# 装配 AsyncGenerator, Callable 依赖，使 usage_export 使用标准接口完成其职责
from collections.abc import AsyncGenerator, Callable

# 装配 Any 依赖，使 usage_export 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import ColumnElement, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import load_only

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord
from app.domains.cost_postings import PostingWindow, posting_fields

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import UsageCostProjection

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.domains.export_delivery import export_size

# 复用共享边界 app.utils.bulk，避免在本模块复制其规则
from app.utils.bulk import BulkExportResponse, query_pages, read_snapshot

# 复用共享边界 app.utils.record_export，避免在本模块复制其规则
from app.utils.record_export import RecordEncoder

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# Preserve CSV order and the existing role-dependent cost columns.
USAGE_CSV_FIELDS = (
    "accounted_at",
    "request_id",
    "accounting_kind",
    "user_id",
    "access_key_id",
    "department_id",
    "project_id",
    "requested_model_raw",
    "requested_collection_id",
    "served_collection_id",
    "collection_version",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
    "reasoning_tokens",
    "quota_eq_amount",
    "usage_quality",
    "evidence_mode",
    "cost_mode",
    "cost_allocation_status",
    "costing_status",
    "reconciliation_status",
)
# 为 usage_export 固定 USAGE_CSV_COST_FIELDS 的成员与顺序，后续处理以此集合为边界
USAGE_CSV_COST_FIELDS = (
    "cost_occurred_at",
    "cost_entry_id",
    "cost_entry_type",
    "provider_id",
    "provider_account_id",
    "target_pool_id",
    "route_target_id",
    "account_model_binding_id",
    "remote_model_id",
    "base_currency",
    "recognized_base_cost",
    "statement_confirmed_base_cost",
)


async def usage_csv_chunks(
    bind: AsyncEngine | AsyncConnection,
    conditions: list[ColumnElement[bool]],
    fields: tuple[str, ...],
    serialize: Callable[[dict[str, Any], UsageCostProjection | None], dict[str, Any]],
    *,
    intent: dict | None = None,
    mail: dict | None = None,
    window: PostingWindow | None = None,
) -> AsyncGenerator[bytes, None]:
    """Read checked fact pages and their costs from one consistent snapshot."""
    # 把资源使用限定在 read_snapshot(bind) 内，退出时交还上下文管理器收尾
    async with read_snapshot(bind) as session:
        # Wide JSON evidence is neither read nor measured when absent from the export.
        names = [name for name in fields if hasattr(UsageRecord, name)]
        # 按此处筛选与映射规则准备 columns，限定后续处理的数据范围
        columns = [getattr(UsageRecord, name) for name in names]
        # 经 select(…).options(…).where 取得 statement，供 usage_csv_chunks 后续步骤使用
        statement = select(UsageRecord).options(load_only(UsageRecord.id, *columns, raiseload=True)).where(*conditions)
        # 异步调用完成后保留 total，供 usage_csv_chunks 后续步骤使用
        if mail is not None:
            statement = statement.where(UsageRecord.id <= mail["max_id"])
        extra = 0
        if window is not None:
            extra = await window.prepare(session, maximum=mail["filters"]["_posting_id"] if mail else None)
            if intent:
                intent["filters"]["_posting_id"] = window.maximum
        total = await export_size(
            session,
            statement,
            UsageRecord.id,
            columns=[UsageRecord.id, *columns],
            intent=intent,
            mail=mail,
            extra_rows=extra,
        )
        # The common encoder keeps the established header and CSV escaping.
        encoder = RecordEncoder(fields)
        # 向调用方逐项交付 encoder.header()
        yield encoder.header()

        # 逐轮处理 query_pages、session、statement、total、UsageRecord.accounted_at，使 usage_csv_chunks 按声明的范围推进
        def export_row(row, projection, cost):
            payload = serialize({name: json_value(getattr(row, name)) for name in names}, projection)
            if window:
                payload.update(
                    cost.fields()
                    if cost
                    else {
                        "base_currency": None,
                        "recognized_base_cost": None,
                        "statement_confirmed_base_cost": None,
                    }
                )
            return payload

        async for rows in query_pages(
            session,
            statement,
            keys=[UsageRecord.accounted_at, UsageRecord.id],
            total=total,
            descending=True,
        ):
            # 经 list 取得 projections，供 usage_csv_chunks 后续步骤使用
            projections = list(
                (
                    await session.execute(
                        select(UsageCostProjection).where(
                            UsageCostProjection.usage_record_id.in_([row.id for row in rows])
                        )
                    )
                ).scalars()
            )
            # 按此处筛选与映射规则准备 by_usage，限定后续处理的数据范围
            by_usage = {item.usage_record_id: item for item in projections}
            # 经 encoder.page 取得 chunk，供 usage_csv_chunks 后续步骤使用
            amounts = await window.amounts(session, [row.id for row in rows]) if window else {}
            chunk = encoder.page(export_row(row, by_usage.get(row.id), amounts.get(row.id)) for row in rows)
            session.expunge_all()
            del rows, projections, by_usage
            yield chunk
        if window:
            async for postings in window.other_postings(session):
                yield encoder.page(posting_fields(*item) for item in postings)
                session.expunge_all()


class UsageExportResponse(BulkExportResponse):
    """Keep the usage route's existing response factory and download filename."""

    def __init__(self, request: Request, chunks: Callable[[], AsyncGenerator[bytes, None]]) -> None:
        """Delegate lifecycle, admission and errors to the common response."""
        # 调用 super(…).__init__ 完成 __init__ 此阶段的边界操作
        super().__init__(request, chunks, filename="usage.csv", media_type="text/csv; charset=utf-8")
