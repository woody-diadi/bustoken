"""Request facts, immutable usage, and split governance/cost dashboard APIs.

Supply management, Key authorization, governance configuration, rate catalog,
and reconciliation endpoints intentionally live in their owning domain routers.

会计/代理只读查询 API：用量事实、网关请求与尝试。
"""

# 模块说明：实现 api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Decimal 依赖，使 api 使用标准接口完成其职责
from decimal import Decimal

# 装配 Annotated, Any, Literal 依赖，使 api 使用标准接口完成其职责
from typing import Annotated, Any, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse, StreamingResponse

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import ColumnElement, case, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.cache_observation，避免在本模块复制其规则
from app.domains.accounting.cache_observation import (
    attempt_cache_observation,
    cache_observation,
    routing_diagnostics,
    summarize_attempt_cache,
)

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.accounting.schemas，避免在本模块复制其规则
from app.domains.accounting.schemas import (
    ApiEnvelope,
    GatewayRequestDetailRead,
    GatewayRequestRead,
    PageData,
    ProviderAttemptRead,
    UsageFactRead,
)

# 复用共享边界 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
from app.domains.accounting.service_tier_observation import public_tier_audit

# Keep export resource lifetimes separate from the read API's domain projections.
from app.domains.accounting.usage_export import (
    USAGE_CSV_COST_FIELDS,
    USAGE_CSV_FIELDS,
    UsageExportResponse,
    usage_csv_chunks,
)

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import (
    COST_VISIBLE_ROLES,
    ENTERPRISE_FINANCE_ROLES,
    ApiBoundaryError,
    enterprise_scope,
    error_response,
    public_model,
    response,
)
from app.domains.cost_postings import PostingWindow

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import RequestCostProjection, UsageCostEntry, UsageCostProjection

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Project

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.domains.usage_visibility import net_usage

# 复用共享边界 app.domains.usage_visibility，避免在本模块复制其规则
from app.domains.usage_visibility import visible_usage_conditions as _visible_usage_conditions

# 复用共享边界 app.utils.pagination，避免在本模块复制其规则
from app.utils.pagination import page_payload as _page

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as _db_time


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Accounting Facts"])

# 价格快照包含供给身份和规则，必须与供应商字段一起按成本可见权限隐藏。
_USAGE_SENSITIVE_FIELDS = frozenset(
    {
        "provider_id",
        "provider_scope_key",
        "provider_account_id",
        "account_scope_key",
        "governance_pricing_snapshot",
        "routing_snapshot",
        "target_pool_id",
        "route_target_id",
        "account_model_binding_id",
        "remote_model_id",
    }
)
# 请求详情中的候选路线与预估快照共用供应侧敏感信息边界。
# The admission quote contains every candidate account and supplier policy, including unused fallback routes.
_REQUEST_SENSITIVE_FIELDS = frozenset({"routing_candidate_snapshot", "estimate_snapshot"})
# 尝试快照可能暴露采购及计费配置，普通成员只能看到脱敏后的业务结果。
_ATTEMPT_SENSITIVE_FIELDS = frozenset(
    {
        "provider_id",
        "provider_scope_key",
        "account_id",
        "account_scope_key",
        "cost_version_id_at_dispatch",
        "raw_usage_snapshot",
        "raw_usage_hash",
        "pricing_snapshot",
        "target_pool_id",
        "route_target_id",
        "account_model_binding_id",
        "remote_model_id",
        "collection_source_id",
    }
)


# 业务意图：从当前用户解析企业/归属范围。
def _owner(user: User, requested: int | None) -> int | None:
    """从当前用户解析企业/归属范围。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return enterprise_scope(user, requested, required=False)


# 业务意图：按角色构造网关请求列表可见性 SQL 条件。
def _visible_request_conditions(user: User, owner: int | None) -> list[Any]:
    """按角色构造网关请求列表可见性 SQL 条件。"""
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions: list[Any] = []
    # 请求查询与用量查询共享企业租户边界。
    if owner is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(GatewayRequest.enterprise_id == owner)
    # 调用 getattr 获取 role，供后续业务分支继续处理。
    role = getattr(user, "role", None)
    # employee 只能看到自己发起的网关请求。
    if role == "employee":
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(GatewayRequest.user_id == user.id)
    # 根据 role == 'department_admin' 选择对应业务分支。
    elif role == "department_admin":
        # 没有部门身份时拒绝可见性，避免空过滤条件放大权限。
        if user.department_id is None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(GatewayRequest.id == -1)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    GatewayRequest.department_id == user.department_id,
                    GatewayRequest.user_primary_department_id == user.department_id,
                )
            )
    # project_manager 通过项目子查询限制请求范围。
    elif role == "project_manager":
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(
            GatewayRequest.project_id.in_(
                select(Project.id).where(
                    Project.enterprise_id == owner,
                    Project.project_manager_id == user.id,
                )
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return conditions


# 业务意图：是否可查看供应侧敏感字段（账户等）.
def _can_view_sensitive_supply(user: User) -> bool:
    """是否可查看供应侧敏感字段（账户等）."""
    # 只有成本可见角色才能看到供应商账号、原始成本等敏感字段。
    return getattr(user, "role", None) in COST_VISIBLE_ROLES


# 业务意图：序列化单条用量投影为 API 响应字典。
def _usage_payload(row: UsageRecord, user: User) -> dict[str, Any]:
    """序列化单条用量投影为 API 响应字典。"""
    # 非成本角色默认隐藏供应侧身份，公共字段仍由模型投影提供。
    hidden = frozenset() if _can_view_sensitive_supply(user) else _USAGE_SENSITIVE_FIELDS
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    payload = public_model(row, hidden=hidden)
    # 经 public_tier_audit 取得 payload['service_tier_audit']，供 _usage_payload 后续步骤使用
    payload["service_tier_audit"] = public_tier_audit(
        (getattr(row, "evidence_snapshot", None) or {}).get("service_tier") or {}
    )
    # 经 cache_observation 取得 payload['cache_observation']，供 _usage_payload 后续步骤使用
    payload["cache_observation"] = cache_observation(
        getattr(row, "raw_usage_snapshot", None),
        quality=getattr(row, "usage_quality", None),
    )
    # 将 payload 交还调用方，作为 _usage_payload 的处理结果
    return payload


# 业务意图：序列化网关请求投影为 API 响应字典。
def _request_payload(row: GatewayRequest, user: User) -> dict[str, Any]:
    """序列化网关请求投影为 API 响应字典。"""
    # 请求路由候选与完整准入价格快照仅对成本可见角色开放。
    hidden = frozenset() if _can_view_sensitive_supply(user) else _REQUEST_SENSITIVE_FIELDS
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    payload = public_model(row, hidden=hidden)
    # 保存 snapshot 的阶段状态，供 _request_payload 后续判断与输出复用
    snapshot = getattr(row, "estimate_snapshot", None) or {}
    # 经 public_tier_audit 取得 payload['service_tier_audit']，供 _request_payload 后续步骤使用
    payload["service_tier_audit"] = public_tier_audit(
        {"client": snapshot.get("client_service_tier"), "policy": snapshot.get("rejected_service_tier_policy")}
    )
    # 将 payload 交还调用方，作为 _request_payload 的处理结果
    return payload


# 业务意图：序列化 ProviderAttempt 投影为 API 响应字典。
def _attempt_payload(row: ProviderAttempt, user: User) -> dict[str, Any]:
    """序列化 ProviderAttempt 投影为 API 响应字典。"""
    # attempt 的供应侧账号、成本版本和原始用量按同一规则脱敏。
    hidden = frozenset() if _can_view_sensitive_supply(user) else _ATTEMPT_SENSITIVE_FIELDS
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    payload = public_model(row, hidden=hidden)
    # 保存 payload['cache_observation'] 的阶段状态，供 _attempt_payload 后续判断与输出复用
    payload["cache_observation"] = attempt_cache_observation(row) if _can_view_sensitive_supply(user) else None
    # 保存 pricing 的阶段状态，供 _attempt_payload 后续判断与输出复用
    pricing = getattr(row, "pricing_snapshot", None) or {}

    # Audit reads only the selected catalog label; diagnostic-only failed attempts need no quote expansion.
    from app.domains.accounting.pricing_snapshot import pricing_snapshot_price_source

    # 经 public_tier_audit 取得 payload['service_tier_audit']，供 _attempt_payload 后续步骤使用
    payload["service_tier_audit"] = public_tier_audit(
        {
            "policy": pricing.get("service_tier_policy"),
            "response_observation": (getattr(row, "raw_usage_snapshot", None) or {}).get("service_tier_observation"),
            "response_contract": pricing.get("response_tier_contract"),
            "price_source": pricing_snapshot_price_source(pricing),
        }
    )
    # 将 payload 交还调用方，作为 _attempt_payload 的处理结果
    return payload


# 业务意图：推导费用分摊状态展示值。
def _cost_allocation_status(projection: UsageCostProjection) -> str:
    """推导费用分摊状态展示值。"""
    # 待订阅分摊优先于一般 pending，保证前端能区分成本待归属原因。
    if projection.pending_subscription_allocation:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "pending_subscription"
    # 成本已完成估值即代表该用量已完成分摊。
    if projection.costing_status == "valued":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "allocated"
    # 失败和不适用状态直接透传，其余状态保持 pending。
    if projection.costing_status in {"failed", "not_applicable"}:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(projection.costing_status)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "pending"


# 业务意图：为用量列表项附加成本字段。
def _attach_usage_cost(
    payload: dict[str, Any],
    projection: UsageCostProjection | None,
    user: User,
) -> dict[str, Any]:
    """为用量列表项附加成本字段。"""
    # 尚无投影时返回可识别的 pending 初始状态，而不是省略成本命名空间。
    if projection is None:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        payload.update(
            {
                "cost_allocation_status": "pending",
                "costing_status": "pending",
                "reconciliation_status": "pending",
            }
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return payload
    # 调用 update 完成当前阶段的外部交互或状态处理。
    payload.update(
        {
            "cost_mode": projection.cost_mode,
            "pending_subscription_allocation": projection.pending_subscription_allocation,
            "cost_allocation_status": _cost_allocation_status(projection),
            "costing_status": projection.costing_status,
            "reconciliation_status": projection.reconciliation_status,
        }
    )
    # 成本金额只对具备供应侧查看权限的角色附加。
    if _can_view_sensitive_supply(user):
        # 调用 update 完成当前阶段的外部交互或状态处理。
        payload.update(
            {
                "base_currency": projection.base_currency,
                "recognized_base_cost": projection.recognized_base_cost,
                "statement_confirmed_base_cost": projection.statement_confirmed_base_cost,
                "cost_failure_code": projection.failure_code,
            }
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：为请求列表项附加成本字段。
def _attach_request_cost(
    payload: dict[str, Any],
    projection: RequestCostProjection | None,
    user: User,
) -> dict[str, Any]:
    """为请求列表项附加成本字段。"""
    # 没有请求成本投影时保持 pending，避免把缺失误报为零成本。
    if projection is None:
        # 调用 update 完成当前阶段的外部交互或状态处理。
        payload.update({"costing_status": "pending", "reconciliation_status": "pending"})
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return payload
    # 调用 update 完成当前阶段的外部交互或状态处理。
    payload.update(
        {
            "pending_subscription_allocation_count": (projection.pending_subscription_allocation_count),
            "costing_status": projection.costing_status,
            "reconciliation_status": projection.reconciliation_status,
        }
    )
    # 请求级成本金额遵循与用量级相同的敏感字段策略。
    if _can_view_sensitive_supply(user):
        # 调用 update 完成当前阶段的外部交互或状态处理。
        payload.update(
            {
                "base_currency": projection.base_currency,
                "recognized_base_cost": projection.recognized_base_cost,
                "statement_confirmed_base_cost": projection.statement_confirmed_base_cost,
            }
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：批量加载 usage_id → 成本投影。
async def _usage_projection_map(
    db: AsyncSession,
    rows: list[UsageRecord],
) -> dict[int, UsageCostProjection]:
    """批量加载 usage_id → 成本投影。"""
    # 准备 ids，作为当前流程的中间状态或输出数据。
    ids = [row.id for row in rows]
    # 空页不执行无意义的 IN 查询。
    if not ids:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 调用 list 获取 projections，供后续业务分支继续处理。
    projections = list(
        (await db.execute(select(UsageCostProjection).where(UsageCostProjection.usage_record_id.in_(ids))))
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {int(item.usage_record_id): item for item in projections}


# 业务意图：批量加载 request_id → 成本投影。
async def _request_projection_map(
    db: AsyncSession,
    rows: list[GatewayRequest],
) -> dict[str, RequestCostProjection]:
    """批量加载 request_id → 成本投影。"""
    # 准备 ids，作为当前流程的中间状态或输出数据。
    ids = [str(row.request_id) for row in rows if getattr(row, "request_id", None)]
    # 空页不执行成本投影查询，保持列表接口低开销。
    if not ids:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {}
    # 调用 list 获取 projections，供后续业务分支继续处理。
    projections = list(
        (await db.execute(select(RequestCostProjection).where(RequestCostProjection.request_id.in_(ids))))
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {str(item.request_id): item for item in projections}


# 业务意图：List immutable QUOTA-EQ facts in the caller's tenant and subject scope.
@router.get("/usage", response_model=ApiEnvelope[PageData[UsageFactRead]])
async def list_usage(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    request_id: str | None = Query(None),
    access_key_id: int | None = Query(None, gt=0),
    department_id: int | None = Query(None, gt=0),
    project_id: int | None = Query(None, gt=0),
    user_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    provider_account_id: int | None = Query(None, gt=0),
    # 集合按稳定身份筛选；池按实际落点筛选，不联查当前池成员。
    collection_id: Annotated[int | None, Query(gt=0)] = None,
    target_pool_id: Annotated[int | None, Query(gt=0)] = None,
    usage_quality: str | None = Query(None),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    List immutable QUOTA-EQ facts in the caller's tenant and subject scope.

    分页查询不可变用量事实列表（Swagger 可见）.

    业务用途：账单/审计查询 QUOTA-EQ 用量事实。
    权限要求：需登录并按企业可见性过滤。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 企业范围和角色条件先在 SQL 层组合，后续所有过滤都不能绕过可见性。
        owner = _owner(current_user, enterprise_id)
        # 调用 _visible_usage_conditions 获取 conditions，供后续业务分支继续处理。
        conditions = _visible_usage_conditions(current_user, owner)
        # 仅追加调用方实际提供的筛选项，避免 None 生成无效 SQL 条件。
        for column, value in (
            (UsageRecord.request_id, request_id),
            (UsageRecord.access_key_id, access_key_id),
            (UsageRecord.department_id, department_id),
            (UsageRecord.project_id, project_id),
            (UsageRecord.user_id, user_id),
            (UsageRecord.provider_id, provider_id),
            (UsageRecord.provider_account_id, provider_account_id),
            (UsageRecord.requested_collection_id, collection_id),
            (UsageRecord.target_pool_id, target_pool_id),
            (UsageRecord.usage_quality, usage_quality),
        ):
            # 每个查询参数都映射到明确的事实列。
            if value is not None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                conditions.append(column == value)
        # 时间区间采用左闭右开，保证相邻导出窗口不重复计算。
        if start_at is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(UsageRecord.accounted_at >= _db_time(start_at))
        # 根据 end_at is not None 选择对应业务分支。
        if end_at is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(UsageRecord.accounted_at < _db_time(end_at))
        # 先取总数再取分页行，并按落账时间和 id 稳定排序。
        total = int(await db.scalar(select(func.count()).select_from(UsageRecord).where(*conditions)) or 0)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(UsageRecord)
                    .where(*conditions)
                    .order_by(UsageRecord.accounted_at.desc(), UsageRecord.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 成本投影批量加载，避免逐条事实触发 N+1 查询。
        projections = await _usage_projection_map(db, rows)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            _page(
                [
                    _attach_usage_cost(_usage_payload(row, current_user), projections.get(int(row.id)), current_user)
                    for row in rows
                ],
                page=page,
                per_page=per_page,
                total=total,
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 企业越权等边界错误统一返回标准错误 envelope。
        return error_response(request, exc)


# 业务意图：Export the caller-visible immutable usage facts with the same redaction rules.
@router.get(
    "/usage/export",
    response_class=StreamingResponse,
    response_model=None,
    responses={
        200: {
            "description": "Caller-visible usage facts as UTF-8 CSV",
            "content": {"text/csv": {"schema": {"type": "string"}}},
        },
        202: {"description": "ZIP email export queued"},
    },
)
async def export_usage(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    request_id: str | None = Query(None),
    access_key_id: int | None = Query(None, gt=0),
    department_id: int | None = Query(None, gt=0),
    project_id: int | None = Query(None, gt=0),
    user_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    provider_account_id: int | None = Query(None, gt=0),
    # 集合按稳定身份筛选；池按实际落点筛选，不联查当前池成员。
    collection_id: Annotated[int | None, Query(gt=0)] = None,
    target_pool_id: Annotated[int | None, Query(gt=0)] = None,
    usage_quality: str | None = Query(None),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    format: Literal["csv"] = Query("csv"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse | JSONResponse:
    """
    Export the caller-visible immutable usage facts with the same redaction rules.

    导出用量事实（文件/批量）.

    业务用途：财务对账导出。
    权限要求：需登录且具备导出权限（见依赖注入）.
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 导出复用列表接口的企业和角色可见性条件，保持两种读取口径一致。
        owner = _owner(current_user, enterprise_id)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 企业范围解析失败时在开始查询前直接结束导出。
        return error_response(request, exc)
    # 调用 _visible_usage_conditions 获取 conditions，供后续业务分支继续处理。
    if start_at is not None and end_at is not None and _db_time(start_at) >= _db_time(end_at):
        return error_response(request, ApiBoundaryError("USAGE_EXPORT_INVALID_RANGE", status_code=400))
    filters = dict(
        enterprise_id=owner,
        request_id=request_id,
        access_key_id=access_key_id,
        department_id=department_id,
        project_id=project_id,
        user_id=user_id,
        provider_id=provider_id,
        provider_account_id=provider_account_id,
        requested_collection_id=collection_id,
        target_pool_id=target_pool_id,
        usage_quality=usage_quality,
        start_at=start_at,
        end_at=end_at,
    )
    if db.bind is None:
        raise RuntimeError("usage export requires a database bind")
    return UsageExportResponse(request, lambda: usage_file_chunks(db.bind, current_user, filters))


def usage_file_chunks(bind, current_user: User, filters: dict, *, mail: dict | None = None):
    """Render the identical authorized projection on both transports."""
    from datetime import datetime

    owner = _owner(current_user, filters["enterprise_id"])
    conditions = _visible_usage_conditions(current_user, owner)
    for key in (
        "request_id",
        "access_key_id",
        "department_id",
        "project_id",
        "user_id",
        "provider_id",
        "provider_account_id",
        "requested_collection_id",
        "target_pool_id",
        "usage_quality",
    ):
        if filters.get(key) is not None:
            conditions.append(getattr(UsageRecord, key) == filters[key])
    dimensions = list(conditions)
    boundaries: dict[str, datetime] = {}
    for field in ("start_at", "end_at"):
        boundary = filters.get(field)
        if boundary is not None:
            instant = _db_time(datetime.fromisoformat(boundary) if isinstance(boundary, str) else boundary)
            boundaries[field] = instant
            conditions.append(
                UsageRecord.accounted_at >= instant if field == "start_at" else UsageRecord.accounted_at < instant
            )
    fields = USAGE_CSV_FIELDS + (USAGE_CSV_COST_FIELDS if _can_view_sensitive_supply(current_user) else ())

    def serialize(payload: dict[str, Any], projection: UsageCostProjection | None) -> dict[str, Any]:
        return _attach_usage_cost(payload, projection, current_user)

    intent = dict(user=current_user, enterprise_id=owner, kind="usage", filters=filters, filename="usage.csv")
    window = None
    if _can_view_sensitive_supply(current_user):
        include_control = not any(
            v is not None for k, v in filters.items() if k not in {"enterprise_id", "start_at", "end_at", "_posting_id"}
        )
        window = PostingWindow(owner, dimensions, boundaries.get("start_at"), boundaries.get("end_at"), include_control)
    return usage_csv_chunks(bind, conditions, fields, serialize, intent=intent, mail=mail, window=window)


@router.get("/gateway-requests", response_model=ApiEnvelope[PageData[GatewayRequestRead]])
async def list_gateway_requests(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    status: str | None = Query(None),
    access_key_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    分页查询网关请求列表.

    业务用途：运营/企业管理员查看代理请求生命周期与状态。
    权限要求：需登录；按企业与角色过滤可见范围。
    关键参数：分页、状态、时间范围、模型等过滤条件见 Query。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 请求列表沿用角色可见性条件，再叠加可选状态和访问密钥筛选。
        owner = _owner(current_user, enterprise_id)
        # 调用 _visible_request_conditions 获取 conditions，供后续业务分支继续处理。
        conditions = _visible_request_conditions(current_user, owner)
        # 未提供的筛选参数不改变默认可见范围。
        if status is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(GatewayRequest.status == status)
        # 根据 access_key_id is not None 选择对应业务分支。
        if access_key_id is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(GatewayRequest.access_key_id == access_key_id)
        # 总数和当前页分开查询，按收到时间与 id 保证分页稳定。
        total = int(await db.scalar(select(func.count()).select_from(GatewayRequest).where(*conditions)) or 0)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(GatewayRequest)
                    .where(*conditions)
                    .order_by(GatewayRequest.received_at.desc(), GatewayRequest.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 请求成本投影按 request_id 批量读取，避免列表项逐条查询。
        projections = await _request_projection_map(db, rows)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            _page(
                [
                    _attach_request_cost(
                        _request_payload(row, current_user),
                        projections.get(str(row.request_id)),
                        current_user,
                    )
                    for row in rows
                ],
                page=page,
                per_page=per_page,
                total=total,
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 企业范围或角色边界错误统一转成标准 envelope。
        return error_response(request, exc)


# 业务意图：查询单个网关请求详情（含 attempts 摘要）.
@router.get(
    "/gateway-requests/{request_id}",
    response_model=ApiEnvelope[GatewayRequestDetailRead],
)
async def gateway_request_detail(
    request_id: str,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    查询单个网关请求详情（含 attempts 摘要）.

    业务用途：排查单请求准入、尝试、结算状态。
    权限要求：需登录且对请求所属企业/范围可见。
    关键参数：request_id 路径参数。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 详情查询先套用请求列表的角色/企业条件，再补充 request_id。
        owner = _owner(current_user, enterprise_id)
        # 调用 _visible_request_conditions 获取 conditions，供后续业务分支继续处理。
        conditions = _visible_request_conditions(current_user, owner)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(GatewayRequest.request_id == request_id)
        # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
        row = (await db.execute(select(GatewayRequest).where(*conditions))).scalar_one_or_none()
        # 不存在或不可见都按同一 404 处理，避免 IDOR 泄露。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("gateway_request_not_found", status_code=404)
        # 调用 list 获取 attempts，供后续业务分支继续处理。
        attempts = list(
            (
                await db.execute(
                    select(ProviderAttempt)
                    .where(
                        ProviderAttempt.enterprise_id == row.enterprise_id,
                        ProviderAttempt.request_id == row.request_id,
                    )
                    .order_by(ProviderAttempt.attempt_no)
                )
            )
            .scalars()
            .all()
        )
        # 同一请求下的 attempts 和 usage facts 分开读取，均绑定企业和 request_id。
        usage = list(
            (
                await db.execute(
                    select(UsageRecord)
                    .where(
                        UsageRecord.enterprise_id == row.enterprise_id,
                        UsageRecord.request_id == row.request_id,
                    )
                    .order_by(UsageRecord.id)
                )
            )
            .scalars()
            .all()
        )
        # 详情中的成本投影也批量加载，保持和列表接口相同的展示状态。
        request_projections = await _request_projection_map(db, [row])
        # 调用 _usage_projection_map 获取 usage_projections，供后续业务分支继续处理。
        usage_projections = await _usage_projection_map(db, usage)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "request": _attach_request_cost(
                    _request_payload(row, current_user),
                    request_projections.get(str(row.request_id)),
                    current_user,
                ),
                "attempts": [_attempt_payload(item, current_user) for item in attempts],
                "cache_summary": summarize_attempt_cache(attempts)
                if _can_view_sensitive_supply(current_user)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None,
                "routing_diagnostics": routing_diagnostics(
                    attempts, request_snapshot=row.routing_candidate_snapshot, enterprise_id=row.enterprise_id
                )
                if _can_view_sensitive_supply(current_user)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None,
                "usage_facts": [
                    _attach_usage_cost(
                        _usage_payload(item, current_user),
                        usage_projections.get(int(item.id)),
                        current_user,
                    )
                    for item in usage
                ],
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 详情边界错误保持与列表接口相同的公开格式。
        return error_response(request, exc)


# 业务意图：分页查询供应侧尝试列表.
class EstimateReview(BaseModel):
    """Supply a statement reference and native token counters, never a replacement charge."""

    model_config = ConfigDict(extra="forbid", strict=True)
    enterprise_id: int = Field(gt=0)
    reference: str = Field(min_length=1, max_length=96, pattern=r"^[\w.\-/]+$")
    usage: dict[str, Any] = Field(min_length=1, max_length=32)
    confirmation: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


@router.post("/usage/{usage_id}/reconcile")
async def reconcile_estimate(
    usage_id: int,
    body: EstimateReview,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Preview a measured correction, then confirm the identical input under the original fact lock."""
    from app.domains.accounting.application import ReplaceUsageCommand, UsageAccountingService
    from app.domains.accounting.contracts import AccountingError, EvidenceMode, UsageQuality, canonical_digest
    from app.domains.accounting.gateway_pricing import FrozenAttemptPricing
    from app.domains.accounting.normalization import normalize_provider_usage
    from app.domains.accounting.repository import SqlAlchemyAccountingRepository
    from app.domains.governance.contracts import GovernanceError, utc_now

    try:
        if current_user.role not in ENTERPRISE_FINANCE_ROLES:
            raise ApiBoundaryError("usage_reconciliation_forbidden", status_code=403)
        owner = _owner(current_user, body.enterprise_id)
        if owner is None or owner != body.enterprise_id:
            raise ApiBoundaryError("usage_reconciliation_forbidden", status_code=403)
        for field, value in body.usage.items():
            values = value if isinstance(value, dict) else {field: value}
            if (
                len(field) > 64
                or len(values) > 16
                or any(
                    len(key) > 64 or type(count) is not int or not 0 <= count <= 10**12 for key, count in values.items()
                )
            ):
                raise ApiBoundaryError("invalid_usage_counters")
        original = await db.scalar(
            select(UsageRecord.id)
            .where(
                UsageRecord.enterprise_id == owner,
                UsageRecord.id == usage_id,
                UsageRecord.accounting_kind == "usage",
                UsageRecord.usage_quality == "estimated",
            )
            .with_for_update()
        )
        repository = SqlAlchemyAccountingRepository(db)
        target = await repository.get_fact(owner, usage_id) if original is not None else None
        if target is None:
            raise ApiBoundaryError("estimated_usage_not_found", status_code=404)
        if await repository.correction_exists(owner, usage_id):
            raise ApiBoundaryError("usage_already_reconciled", status_code=409)
        now = utc_now()
        evidence = {"statement_reference": body.reference, "operator_user_id": current_user.id}
        normalized = normalize_provider_usage(
            {"usage": body.usage},
            target.context.client_type,
            evidence_version=canonical_digest({"usage": body.usage, **evidence}),
        )
        frozen = dict(target.governance_pricing_snapshot or {})
        price = FrozenAttemptPricing.from_snapshot(dict(frozen["attempt_pricing"]))
        actual = price.value_actual(
            normalized.normalized_quantities,
            evidence={"raw_usage": normalized.raw_usage.to_json(), **evidence},
            occurred_at=now,
            billing_service_tier=frozen.get("actual_valuation", {}).get("service_tier"),
        ).quota_eq_amount
        summary = {
            "estimated": format(target.quota_eq_amount, "f"),
            "actual": format(actual, "f"),
            "delta": format(actual - target.quota_eq_amount, "f"),
        }
        confirmation = canonical_digest(
            {
                "fact": target.fact_payload_hash,
                "evidence": normalized.raw_usage.evidence_version,
                **summary,
            }
        )
        if body.confirmation is None:
            await db.rollback()
            return response(request, {**summary, "confirmation": confirmation})
        if body.confirmation != confirmation:
            raise ApiBoundaryError("usage_preview_changed", status_code=409)
        result = await UsageAccountingService.append_correction(
            repository,
            ReplaceUsageCommand(
                enterprise_id=owner,
                target_fact_id=usage_id,
                normalization=normalized,
                usage_quality=UsageQuality.EXACT,
                evidence_mode=EvidenceMode.VENDOR_STATEMENT,
                evidence_snapshot=evidence,
                reason_code="statement_verified",
                corrected_at=now,
            ),
        )
        await db.commit()
        return response(request, {**summary, "replacement_id": result.correction.replacement.id})
    except ApiBoundaryError as exc:
        await db.rollback()
        return error_response(request, exc)
    except (AccountingError, GovernanceError) as exc:
        await db.rollback()
        return error_response(request, ApiBoundaryError(exc.code, status_code=409))
    except (KeyError, TypeError, ValueError, ArithmeticError):
        await db.rollback()
        return error_response(request, ApiBoundaryError("invalid_usage_counters"))


@router.get("/provider-attempts", response_model=ApiEnvelope[PageData[ProviderAttemptRead]])
async def list_provider_attempts(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    request_id: str | None = Query(None),
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    分页查询供应侧尝试列表.

    业务用途：排查账户切换、重试与上游状态码。
    权限要求：需登录；敏感供应字段受 _can_view_sensitive_supply 约束。
    关键参数：request_id 过滤、分页参数。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # attempt 可见性通过关联的 GatewayRequest 子查询继承请求角色范围。
        owner = _owner(current_user, enterprise_id)
        # 调用 _visible_request_conditions 获取 request_conditions，供后续业务分支继续处理。
        request_conditions = _visible_request_conditions(current_user, owner)
        # 调用 where 获取 visible_ids，供后续业务分支继续处理。
        visible_ids = select(GatewayRequest.request_id).where(*request_conditions)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions: list[ColumnElement[bool]] = [ProviderAttempt.request_id.in_(visible_ids)]
        # 企业、request_id 和状态条件均为可选附加过滤。
        if owner is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ProviderAttempt.enterprise_id == owner)
        # 根据 request_id is not None 选择对应业务分支。
        if request_id is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ProviderAttempt.request_id == request_id)
        # 根据 status is not None 选择对应业务分支。
        if status is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ProviderAttempt.status == status)
        # 统计和分页查询使用同一组条件，避免 total 与 items 不一致。
        total = int(await db.scalar(select(func.count()).select_from(ProviderAttempt).where(*conditions)) or 0)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(ProviderAttempt)
                    .where(*conditions)
                    .order_by(ProviderAttempt.created_at.desc(), ProviderAttempt.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # attempt 读模型统一按当前角色脱敏供应侧字段。
        return response(
            request,
            _page([_attempt_payload(row, current_user) for row in rows], page=page, per_page=per_page, total=total),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 读取范围错误统一由 API 边界处理。
        return error_response(request, exc)


# 业务意图：Return governance usage and actual cost as separate namespaces.
@router.get("/dashboard/overview")
async def dashboard_overview(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Return governance usage and actual cost as separate namespaces.

    会计/用量仪表盘聚合概览.

    业务用途：首页统计卡片数据。
    权限要求：需登录。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 概览先按用量事实计算治理命名空间，保持与实际成本完全分离。
        owner = _owner(current_user, enterprise_id)
        # 调用 _visible_usage_conditions 获取 usage_conditions，供后续业务分支继续处理。
        usage_conditions = _visible_usage_conditions(current_user, owner)
        # 时间筛选同样采用左闭右开，确保概览窗口可拼接。
        if start_at is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            usage_conditions.append(UsageRecord.accounted_at >= _db_time(start_at))
        # 根据 end_at is not None 选择对应业务分支。
        if end_at is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            usage_conditions.append(UsageRecord.accounted_at < _db_time(end_at))
        # 调用 one 获取 usage_row，供后续业务分支继续处理。
        usage_row = (
            await db.execute(
                select(
                    func.coalesce(func.sum(net_usage(UsageRecord.request_count)), 0),
                    func.coalesce(func.sum(net_usage(UsageRecord.quota_eq_amount)), 0),
                    func.coalesce(func.sum(net_usage(UsageRecord.input_tokens)), 0),
                    func.coalesce(func.sum(net_usage(UsageRecord.output_tokens)), 0),
                    func.coalesce(func.sum(net_usage(UsageRecord.cache_read_tokens)), 0),
                    func.coalesce(func.sum(net_usage(UsageRecord.cache_creation_tokens)), 0),
                    func.coalesce(func.sum(net_usage(UsageRecord.reasoning_tokens)), 0),
                ).where(*usage_conditions)
            )
        ).one()
        # 准备 governance_usage，作为当前流程的中间状态或输出数据。
        governance_usage = {
            "request_count": int(usage_row[0] or 0),
            "quota_eq_amount": Decimal(str(usage_row[1] or 0)),
            "input_tokens": int(usage_row[2] or 0),
            "output_tokens": int(usage_row[3] or 0),
            "cache_read_tokens": int(usage_row[4] or 0),
            "cache_creation_tokens": int(usage_row[5] or 0),
            "reasoning_tokens": int(usage_row[6] or 0),
        }
        # 准备 actual_cost，作为当前流程的中间状态或输出数据。
        actual_cost: dict[str, Any] | None = None
        # 只有成本可见角色查询供应侧金额，其他角色保留明确的脱敏标记。
        if getattr(current_user, "role", None) in COST_VISIBLE_ROLES:
            # 准备 cost_conditions，作为当前流程的中间状态或输出数据。
            cost_conditions: list[Any] = []
            # 成本聚合复用企业和时间范围，但来源是 UsageCostEntry 而非治理事实。
            if owner is not None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                cost_conditions.append(UsageCostEntry.enterprise_id == owner)
            # 根据 start_at is not None 选择对应业务分支。
            if start_at is not None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                cost_conditions.append(UsageCostEntry.occurred_at >= _db_time(start_at))
            # 根据 end_at is not None 选择对应业务分支。
            if end_at is not None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                cost_conditions.append(UsageCostEntry.occurred_at < _db_time(end_at))
            # 调用 case 获取 signed，供后续业务分支继续处理。
            signed = case(
                (UsageCostEntry.direction == "debit", UsageCostEntry.base_amount),
                else_=-UsageCostEntry.base_amount,
            )
            # 调用 all 获取 rows，供后续业务分支继续处理。
            rows = (
                await db.execute(
                    select(
                        UsageCostEntry.base_currency,
                        func.coalesce(func.sum(signed), 0),
                    )
                    .where(*cost_conditions)
                    .group_by(UsageCostEntry.base_currency)
                    .order_by(UsageCostEntry.base_currency)
                )
            ).all()
            # 按基础币种返回净额，并标记数据来源以便前端正确解释。
            actual_cost = {
                "by_base_currency": [
                    {"base_currency": currency, "recognized_base_cost": Decimal(str(amount or 0))}
                    for currency, amount in rows
                ],
                "source": "usage_cost_entries_net",
            }
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "governance_usage": governance_usage,
                "actual_cost": actual_cost,
                "actual_cost_redacted": actual_cost is None,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 企业范围边界错误不进入任何聚合查询。
        return error_response(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]


@router.get("/export-jobs/{job_id}")
async def export_job_status(
    job_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return only the signed-in user's export delivery state."""
    from app.domains.export_delivery import job_status

    try:
        return response(request, await job_status(db, current_user, job_id))
    except ApiBoundaryError as exc:
        return error_response(request, exc)
