"""Bounded, permission-scoped cache evidence aggregates, independent of accounting correction rows."""

# 装配 UTC, datetime, timedelta 依赖，使 cache_api 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Any, Literal 依赖，使 cache_api 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import AwareDatetime, BaseModel

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, case, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import aliased

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.api，避免在本模块复制其规则
from app.domains.accounting.api import _visible_request_conditions

# 复用共享边界 app.domains.accounting.cache_observation，避免在本模块复制其规则
from app.domains.accounting.cache_observation import ROUTING_REASONS

# 复用共享边界 app.domains.accounting.cache_observation_sql，避免在本模块复制其规则
from app.domains.accounting.cache_observation_sql import cache_expressions

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.analytics.schemas，避免在本模块复制其规则
from app.domains.analytics.schemas import ApiEnvelope

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import COST_VISIBLE_ROLES, ApiBoundaryError, enterprise_scope, error_response, response

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime


# 经 APIRouter 取得 router，供 cache_api 后续步骤使用
router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])


# 定义 LogicalCacheSummary，集中描述该类型的数据与行为
class LogicalCacheSummary(BaseModel):
    # 保存 basis 的阶段状态，供 cache_api 后续判断与输出复用
    basis: Literal["logical_request_final_attempt"] = "logical_request_final_attempt"
    # 固定 requests 的字段类型边界，供构造与后续校验保持一致
    requests: int
    # 固定 known_requests 的字段类型边界，供构造与后续校验保持一致
    known_requests: int
    # 固定 unknown_requests 的字段类型边界，供构造与后续校验保持一致
    unknown_requests: int
    # 固定 hit_requests 的字段类型边界，供构造与后续校验保持一致
    hit_requests: int
    # 固定 coverage_ratio 的字段类型边界，供构造与后续校验保持一致
    coverage_ratio: float | None
    # 固定 hit_ratio 的字段类型边界，供构造与后续校验保持一致
    hit_ratio: float | None


# 定义 CacheWindowRead，集中描述该类型的数据与行为
class CacheWindowRead(BaseModel):
    # 保存 basis 的阶段状态，供 cache_api 后续判断与输出复用
    basis: Literal["attempt"] = "attempt"
    # 固定 window 的字段类型边界，供构造与后续校验保持一致
    window: dict[str, str]
    # 固定 attempts 的字段类型边界，供构造与后续校验保持一致
    attempts: int
    # 固定 known_attempts 的字段类型边界，供构造与后续校验保持一致
    known_attempts: int
    # 固定 unknown_attempts 的字段类型边界，供构造与后续校验保持一致
    unknown_attempts: int
    # 固定 coverage_ratio 的字段类型边界，供构造与后续校验保持一致
    coverage_ratio: float | None
    # 固定 cache_read_tokens 的字段类型边界，供构造与后续校验保持一致
    cache_read_tokens: int
    # 固定 total_input_tokens 的字段类型边界，供构造与后续校验保持一致
    total_input_tokens: int
    # 固定 read_ratio 的字段类型边界，供构造与后续校验保持一致
    read_ratio: float | None
    # 固定 routing_reasons 的字段类型边界，供构造与后续校验保持一致
    routing_reasons: list[dict[str, Any]]
    # 固定 request_summary 的字段类型边界，供构造与后续校验保持一致
    request_summary: LogicalCacheSummary


@router.get("/cache", response_model=ApiEnvelope[CacheWindowRead])
async def cache_window(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = None,
    end_at: AwareDatetime | None = None,
    access_key_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    account_id: int | None = Query(None, gt=0),
    collection_id: int | None = Query(None, gt=0),
    target_pool_id: int | None = Query(None, gt=0),
    remote_model_id: str | None = Query(None, max_length=255),
    department_id: int | None = Query(None, gt=0),
    project_id: int | None = Query(None, gt=0),
    request_id: str | None = Query(None, max_length=64),
    protocol: Literal["openai_chat", "openai_responses", "anthropic_messages"] | None = None,
    model: str | None = Query(None, max_length=255),
    status: str | None = Query(None, max_length=32),
    observation: Literal["known", "unknown", "hit", "miss"] | None = None,
    routing_reason: str | None = Query(None, max_length=64),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(get_current_user),
) -> JSONResponse:
    """All persisted attempts in [prepared_at start,end); ratios exclude unknown evidence.

    Logical requests are deduplicated within that selection; only their global final attempt,
    when selected and fully accounted, supplies known/hit evidence. Corrections never add requests.
    """
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 用 COST_VISIBLE_ROLES、getattr、current_user 守住此处前置约束，不满足合法路径时立即拒绝继续
        if getattr(current_user, "role", None) not in COST_VISIBLE_ROLES:
            # 终止 cache_window 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("permission_denied", status_code=403)
        # 经 enterprise_scope 取得 owner，供 cache_window 后续步骤使用
        owner = enterprise_scope(current_user, enterprise_id, required=False)
        # 保存 end 的阶段状态，供 cache_window 后续判断与输出复用
        end = end_at or datetime.now(UTC)
        # 保存 start 的阶段状态，供 cache_window 后续判断与输出复用
        start = start_at or end - timedelta(days=7)
        # 用 start、end、timedelta 守住此处前置约束，不满足合法路径时立即拒绝继续
        if start >= end or end - start > timedelta(days=31):
            # 终止 cache_window 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("cache_window_invalid", status_code=400)
        # 用 routing_reason、ROUTING_REASONS 守住此处前置约束，不满足合法路径时立即拒绝继续
        if routing_reason is not None and routing_reason not in ROUTING_REASONS | {"unknown"}:
            # 终止 cache_window 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("cache_routing_reason_invalid", status_code=400)
        # 经 _visible_request_conditions 取得 conditions，供 cache_window 后续步骤使用
        conditions = _visible_request_conditions(current_user, owner)
        # 推进 conditions 的累计状态，让后续判定包含本轮处理结果
        conditions += [
            ProviderAttempt.prepared_at >= db_datetime(start),
            ProviderAttempt.prepared_at < db_datetime(end),
        ]
        # 逐轮处理 GatewayRequest.access_key_id、access_key_id、ProviderAttempt.pr…，使 cache_window 按声明的范围推进
        for column, value in (
            (GatewayRequest.access_key_id, access_key_id),
            (ProviderAttempt.provider_id, provider_id),
            (ProviderAttempt.account_id, account_id),
            (ProviderAttempt.served_collection_id, collection_id),
            (ProviderAttempt.target_pool_id, target_pool_id),
            (ProviderAttempt.remote_model_id, remote_model_id),
            (GatewayRequest.department_id, department_id),
            (GatewayRequest.project_id, project_id),
            (GatewayRequest.request_id, request_id),
            (GatewayRequest.client_type, protocol),
            (ProviderAttempt.status, status),
        ):
            # 依据 value 区分处理路径，保证 cache_window 只执行适用分支
            if value is not None:
                # 通过 conditions.append 维护 cache_window 的阶段集合，使后续成员处理基于最新状态
                conditions.append(column == value)
        # 依据 model 区分处理路径，保证 cache_window 只执行适用分支
        if model is not None:
            # 通过 conditions.append 维护 cache_window 的阶段集合，使后续成员处理基于最新状态
            conditions.append(ProviderAttempt.remote_model_id == model)
        # 经 cache_expressions 取得 (known, read, total)，供 cache_window 后续步骤使用
        known, read, total = cache_expressions(ProviderAttempt)
        # 经 func.json_unquote 取得 raw_reason，供 cache_window 后续步骤使用
        raw_reason = func.json_unquote(
            func.json_extract(ProviderAttempt.pricing_snapshot, "$.routing_diagnostic.reason")
        )
        # 经 case 取得 reason，供 cache_window 后续步骤使用
        reason = case((raw_reason.in_(sorted(ROUTING_REASONS)), raw_reason), else_="unknown")
        # 依据 routing_reason 区分处理路径，保证 cache_window 只执行适用分支
        if routing_reason is not None:
            # 通过 conditions.append 维护 cache_window 的阶段集合，使后续成员处理基于最新状态
            conditions.append(reason == routing_reason)
        # 依据 observation 区分处理路径，保证 cache_window 只执行适用分支
        if observation is not None:
            # 通过 conditions.append 维护 cache_window 的阶段集合，使后续成员处理基于最新状态
            conditions.append(
                {"known": known, "unknown": ~known, "hit": known & (read > 0), "miss": known & (read == 0)}[observation]
            )
        # 经 and_ 取得 joined，供 cache_window 后续步骤使用
        joined = and_(
            GatewayRequest.enterprise_id == ProviderAttempt.enterprise_id,
            GatewayRequest.request_id == ProviderAttempt.request_id,
        )

        # 定义函数 scoped，接收 statement
        def scoped(statement):
            # 将 statement.select_from(…).join(…).where、conditions、sta… 交还调用方，作为 scoped 的处理结果
            return statement.select_from(ProviderAttempt).join(GatewayRequest, joined).where(*conditions)

        # 经 Await.one 取得 row，供 cache_window 后续步骤使用
        row = (
            await db.execute(
                scoped(
                    select(
                        func.count(),
                        func.sum(case((known, 1), else_=0)),
                        func.sum(case((known, read), else_=0)),
                        func.sum(case((known, total), else_=0)),
                    )
                )
            )
        ).one()
        # 按此处筛选与映射规则准备 (count, covered, reads, inputs)，限定后续处理的数据范围
        count, covered, reads, inputs = [int(value or 0) for value in row]
        # 按查询约定提取 reasons，让后续逻辑区分空结果和实际记录
        reasons = (await db.execute(scoped(select(reason.label("reason"), func.count())).group_by(reason))).all()
        # 经 aliased 取得 later，供 cache_window 后续步骤使用
        later = aliased(ProviderAttempt)
        # 保存 final 的阶段状态，供 cache_window 后续判断与输出复用
        final = (
            ~select(later.id)
            .where(
                later.enterprise_id == ProviderAttempt.enterprise_id,
                later.request_id == ProviderAttempt.request_id,
                later.attempt_no > ProviderAttempt.attempt_no,
            )
            .exists()
        )
        # 保存 final_known 的阶段状态，供 cache_window 后续判断与输出复用
        final_known = final & known & (GatewayRequest.status == "accounted") & GatewayRequest.completed_at.is_not(None)
        # 经 scoped(…).group_by(…).subquery 取得 groups，供 cache_window 后续步骤使用
        groups = (
            scoped(
                select(
                    func.max(case((final_known, 1), else_=0)).label("known"),
                    func.max(case((final_known & (read > 0), 1), else_=0)).label("hit"),
                )
            )
            .group_by(ProviderAttempt.enterprise_id, ProviderAttempt.request_id)
            .subquery()
        )
        # 经 Await.one 取得 requests，供 cache_window 后续步骤使用
        requests = (
            await db.execute(select(func.count(), func.sum(groups.c.known), func.sum(groups.c.hit)).select_from(groups))
        ).one()
        # 按此处筛选与映射规则准备 (request_count, request_known, hits)，限定后续处理的数据范围
        request_count, request_known, hits = [int(value or 0) for value in requests]
        # 将 response、request、count、covered、reads 交还调用方，作为 cache_window 的处理结果
        return response(
            request,
            {
                "basis": "attempt",
                "window": {"start_at": start.isoformat(), "end_at": end.isoformat(), "field": "prepared_at"},
                "attempts": count,
                "known_attempts": covered,
                "unknown_attempts": count - covered,
                "coverage_ratio": covered / count if count else None,
                "cache_read_tokens": reads,
                "total_input_tokens": inputs,
                "read_ratio": reads / inputs if inputs else None,
                "routing_reasons": [{"reason": key, "count": int(value)} for key, value in reasons],
                "request_summary": {
                    "basis": "logical_request_final_attempt",
                    "requests": request_count,
                    "known_requests": request_known,
                    "unknown_requests": request_count - request_known,
                    "hit_requests": hits,
                    "coverage_ratio": request_known / request_count if request_count else None,
                    "hit_ratio": hits / request_known if request_known else None,
                },
            },
        )
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ApiBoundaryError as error:
        # 将 error_response、request、error 交还调用方，作为 cache_window 的处理结果
        return error_response(request, error)
