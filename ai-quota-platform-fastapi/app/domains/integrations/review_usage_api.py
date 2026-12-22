"""Tenant-isolated, non-billing local review usage queries."""

# 模块说明：实现 review_usage_api 的职责、边界和可观察行为。

# 装配 UTC, timedelta 依赖，使 review_usage_api 使用标准接口完成其职责
from datetime import UTC, timedelta

# 装配 Annotated, Literal 依赖，使 review_usage_api 使用标准接口完成其职责
from typing import Annotated, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import case, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_admin_or_enterprise_owner

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import json_value

# 复用共享边界 app.domains.integrations.review_usage_models，避免在本模块复制其规则
from app.domains.integrations.review_usage_models import ContentReviewCall

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import loaded_column_value, utc_naive_now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter()


# 业务意图：Return safe call identities and known usage; incomplete calls remain visible.
@router.get("/review-usage")
async def review_usage(
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    provider_account_id: int | None = Query(None, gt=0),
    provider_model_id: int | None = Query(None, gt=0),
    collection_id: Annotated[int | None, Query(gt=0)] = None,
    purpose: Literal["runtime", "preview", "evaluation"] | None = Query(None),
    request_id: str | None = Query(None, max_length=64),
    context_id: str | None = Query(None, max_length=64),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    """Return safe call identities and known usage; incomplete calls remain visible."""
    # 准备 selected，作为当前流程的中间状态或输出数据。
    if not current_user.is_admin() and enterprise_id not in (None, current_user.enterprise_id):
        # 将 error 交还调用方，作为 review_usage 的处理结果
        return error("permission_denied", 403)
    # 保存 selected 的阶段状态，供 review_usage 后续判断与输出复用
    selected = enterprise_id if current_user.is_admin() else current_user.enterprise_id
    # 根据 selected is None 选择对应业务分支。
    if selected is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("enterprise_id_required", 400)
    # 准备 call，作为当前流程的中间状态或输出数据。
    call = ContentReviewCall
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [call.enterprise_id == selected]
    # 遍历 ((call.provider_account_id, provider_account_id), (call.provider_model_…，逐项执行当前集合的处理逻辑。
    for column, value in (
        (call.provider_account_id, provider_account_id),
        (call.provider_model_id, provider_model_id),
        (call.collection_id, collection_id),
        (call.purpose, purpose),
        (call.request_id, request_id),
        (call.context_id, context_id),
    ):
        # 根据 value is not None 选择对应业务分支。
        if value is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(column == value)
    # 准备 start，作为当前流程的中间状态或输出数据。
    start = start_at or utc_naive_now() - timedelta(days=7)
    # 准备 end，作为当前流程的中间状态或输出数据。
    end = end_at or utc_naive_now()
    # 调用 extend 完成当前阶段的外部交互或状态处理。
    conditions.extend(
        [
            call.created_at >= (start.astimezone(UTC).replace(tzinfo=None) if start.tzinfo else start),
            call.created_at <= (end.astimezone(UTC).replace(tzinfo=None) if end.tzinfo else end),
        ]
    )
    # 调用 one 获取 summary，供后续业务分支继续处理。
    summary = (
        (
            await db.execute(
                select(
                    func.count().label("calls"),
                    func.sum(call.input_tokens).label("known_input_tokens"),
                    func.sum(call.output_tokens).label("known_output_tokens"),
                    func.sum(case((call.usage_quality != "known", 1), else_=0)).label("incomplete_usage_calls"),
                    func.sum(case((call.status == "started", 1), else_=0)).label("unfinished_calls"),
                    func.sum(case((call.status.in_(["error", "interrupted"]), 1), else_=0)).label("failed_calls"),
                ).where(*conditions)
            )
        )
        .mappings()
        .one()
    )
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(call)
                .where(*conditions)
                .order_by(call.created_at.desc(), call.id.desc())
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data=json_value(
            {
                "items": [
                    {column.name: loaded_column_value(row, column.name) for column in call.__table__.columns}
                    for row in rows
                ],
                "total": summary["calls"],
                "summary": dict(summary),
                "page": page,
                "per_page": per_page,
                "billing_scope": "internal_review_only",
            }
        )
    )
