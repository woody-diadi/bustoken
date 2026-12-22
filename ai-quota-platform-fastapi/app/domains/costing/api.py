"""Independent FastAPI router for cost configuration, ledger, and reconciliation.

实际成本配置、台账与对账的独立 FastAPI 路由。

覆盖成本版本/汇率、预算、订阅关账请求与对账批次等管理 API。
"""

# 模块说明：实现 api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 api 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 api 使用标准接口完成其职责
from decimal import Decimal

# 预算创建的最后兜底仅记录内部异常，响应使用稳定业务消息。
import logging

# 装配 Any, cast 依赖，使 api 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid 依赖，使 api 使用标准接口完成其职责
import uuid

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# HTTP instants require an explicit offset; naive UTC is reserved for persistence.
from pydantic import AwareDatetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import error_response as build_error_response

# 复用共享边界 app.core.api_response，避免在本模块复制其规则
from app.core.api_response import response as build_response

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.enterprise_scope，避免在本模块复制其规则
from app.core.enterprise_scope import EnterpriseScopeError, resolve_enterprise_scope

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import commit_and_refresh as _commit

# 预算写入集中复用前置校验、主体归属和事务失败转换。
from app.domains.costing.budget_mutations import create_financial_budget_draft
from app.domains.costing.budget_warnings import set_source, source_of, warning_views

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    CostingError,
    ReconciliationDifferenceType,
    decimal_value,
)

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    EnterpriseFxRateVersion,
    FinancialBudgetPeriod,
    ProviderAccountCostRateLine,
    ProviderAccountCostVersion,
    ProviderStatementItem,
    ReconciliationBatch,
    ReconciliationMatch,
    SubscriptionBillingCycle,
    SubscriptionCostPeriod,
    UsageCostEntry,
)

# 复用共享边界 app.domains.costing.reconciliation_mutations，避免在本模块复制其规则
from app.domains.costing.reconciliation_mutations import apply_statement_adjustments

# 复用共享边界 app.domains.costing.schemas，避免在本模块复制其规则
from app.domains.costing.schemas import (
    ApiEnvelope,
    BudgetWarningSource,
    CostOverviewRead,
    CostRateLineCreate,
    CostRateLineRead,
    CostVersionCreate,
    CostVersionRead,
    FinancialBudgetCreate,
    FinancialBudgetRead,
    FxVersionCreate,
    FxVersionRead,
    PageData,
    ProviderStatementItemCreate,
    ProviderStatementItemRead,
    ReconciliationBatchRead,
    ReconciliationMatchCreate,
    ReconciliationMatchRead,
    StatementSettlementCreate,
    StatementSettlementPreviewRead,
    SubscriptionCostPeriodRead,
    SubscriptionCycleRead,
    UsageCostEntryRead,
)

# 复用共享边界 app.domains.costing.statement_settlement，避免在本模块复制其规则
from app.domains.costing.statement_settlement import preview_statement_settlement

# 复用共享边界 app.domains.costing.version_mutations，避免在本模块复制其规则
from app.domains.costing.version_mutations import (
    create_cost_rate_line as create_cost_rate_line_in_transaction,
)

# 复用共享边界 app.domains.costing.version_mutations，避免在本模块复制其规则
from app.domains.costing.version_mutations import (
    create_cost_version_draft,
    publish_cost_version_draft,
)

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import public_columns
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用共享边界 app.i18n.translator，避免在本模块复制其规则
from app.i18n.translator import resolve_error_message

# 复用共享边界 app.utils.pagination，避免在本模块复制其规则
from app.utils.pagination import page_payload

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value as serialize_json

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as _db_time

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as _now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Actual Cost"])
# 准备 _WRITE_ROLES，作为当前流程的中间状态或输出数据。
_WRITE_ROLES = {"admin", "enterprise_owner", "finance_admin", "operations_admin"}
# 准备 _PUBLISH_ROLES，作为当前流程的中间状态或输出数据。
_PUBLISH_ROLES = {"admin", "enterprise_owner", "finance_admin"}


# 业务意图：解析 ISO datetime 字段为 DB 时间；required=False 允许 None。
def _datetime(value: Any, field: str, *, required: bool = True) -> datetime | None:
    """解析 ISO datetime 字段为 DB 时间；required=False 允许 None。"""
    # 根据 value is None and (not required) 选择对应业务分支。
    if value is None and not required:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 路由层同时接受 FastAPI 已解析的 datetime 和直调测试传入的 ISO 字符串。
    try:
        # 准备 parsed，作为当前流程的中间状态或输出数据。
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("invalid_request", f"{field} must be ISO datetime", status_code=400) from exc
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _db_time(parsed)


# 业务意图：Preserve the costing API's existing Decimal, timestamp and container format.
def _json(value: Any) -> Any:
    """Preserve the costing API's existing Decimal, timestamp and container format."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return serialize_json(value, bytes_hex=False, time_iso=False, sequence_types=(list, tuple))


# 业务意图：Export loaded public columns without implicit ORM I/O.
def _public(model: Any) -> dict[str, Any]:
    """Export loaded public columns without implicit ORM I/O."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return public_columns(model, serializer=_json)


# 业务意图：对账匹配行公开视图，返回实体差异类型和本位币差额。
def _reconciliation_match_public(model: ReconciliationMatch) -> dict[str, Any]:
    """对账匹配行公开视图，返回实体差异类型和本位币差额。"""
    # 调用 _public 获取 payload，供后续业务分支继续处理。
    payload = _public(model)
    # 调用 dict 获取 evidence，供后续业务分支继续处理。
    evidence = dict(model.evidence_snapshot or {})
    # 调用 get 获取 payload['base_currency_difference']，供后续业务分支继续处理。
    payload["base_currency_difference"] = evidence.get("base_currency_difference")
    # 调用 get 获取 payload['base_currency']，供后续业务分支继续处理。
    payload["base_currency"] = (evidence.get("settlement_plan") or {}).get("base_currency")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return payload


# 业务意图：Build the costing envelope without changing amount or time formatting.
def _response(request: Request, data: Any, *, status_code: int = 200) -> JSONResponse:
    """Build the costing envelope without changing amount or time formatting."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_response(request, data, status_code=status_code, serializer=_json)


# 业务意图：Preserve domain error details and explicit retryability in the common envelope.
def _error(request: Request, error: Exception) -> JSONResponse:
    """Preserve domain error details and explicit retryability in the common envelope."""
    # 根据 isinstance(error, CostingError) 选择对应业务分支。
    if isinstance(error, CostingError):
        # 准备 message，作为当前流程的中间状态或输出数据。
        message = error.message
        # 预算与既有对账错误共用语言上下文，稳定错误码不直接作为用户提示。
        if error.code.startswith(("reconciliation_", "statement_batch_", "financial_budget_")):
            # 调用 resolve_error_message 获取 message，供后续业务分支继续处理。
            message = resolve_error_message(message, lang=_current_language.get(None), fallback=message)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return build_error_response(
            request,
            error.code,
            message,
            status_code=error.status_code,
            details=error.details,
            retryable=error.retryable,
            serializer=_json,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return build_error_response(request, "costing_operation_failed", str(error), serializer=_json)


# 业务意图：Require a costing enterprise while preserving costing's authorization error codes.
def _enterprise(user: User, requested: int | None) -> int:
    """Require a costing enterprise while preserving costing's authorization error codes."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cast(int, resolve_enterprise_scope(user, requested))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except EnterpriseScopeError as exc:
        # 根据 exc.reason == 'selection' 选择对应业务分支。
        if exc.reason == "selection":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("enterprise_selection_required", status_code=400) from None
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("costing_enterprise_forbidden", status_code=403) from None


# 业务意图：校验写权限；publish=True 时要求发布角色。
def _authorize(user: User, *, publish: bool = False) -> None:
    """校验写权限；publish=True 时要求发布角色。"""
    # 发布会改变生效合同，权限集合故意比普通草稿写入更窄。
    # 成本属于实际企业采购，平台角色仅保留脱敏只读总览。
    if user.is_admin() or user.enterprise_id is None:
        # 终止 _authorize 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("costing_write_forbidden", status_code=403)
    # 保存 allowed 的阶段状态，供 _authorize 后续判断与输出复用
    allowed = _PUBLISH_ROLES if publish else _WRITE_ROLES
    # 根据 user.role not in allowed 选择对应业务分支。
    if user.role not in allowed:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("costing_write_forbidden", status_code=403)


# 业务意图：校验读权限（与写角色集合相同）。
def _authorize_read(user: User) -> None:
    """校验读权限（与写角色集合相同）。"""
    # 根据 user.role not in _WRITE_ROLES 选择对应业务分支。
    if user.role not in _WRITE_ROLES:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("costing_read_forbidden", status_code=403)


# 业务意图：提交并 refresh 模型。
async def _commit_refresh(db: AsyncSession, model: Any) -> Any:
    """提交并 refresh 模型。"""
    # 调用 _commit 完成当前阶段的外部交互或状态处理。
    await _commit(db)
    # 调用 refresh 完成当前阶段的外部交互或状态处理。
    await db.refresh(model)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return model


# 业务意图：通用企业内分页列表。
async def _page(
    db: AsyncSession,
    model: Any,
    clauses: tuple[Any, ...],
    *,
    page: int,
    per_page: int,
    order_by: Any,
) -> dict[str, Any]:
    """通用企业内分页列表。"""
    # 总数与数据查询复用同一组租户条件，避免页码信息和实际结果口径不一致。
    total = (await db.execute(select(func.count()).select_from(model).where(*clauses))).scalar_one()
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(model).where(*clauses).order_by(order_by).offset((page - 1) * per_page).limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    warning_info = await warning_views(db, rows) if model is FinancialBudgetPeriod else {}
    return page_payload(
        [{**_public(row), **warning_info.get(row.id, {})} for row in rows],
        page=page,
        per_page=per_page,
        total=total,
        include_pages=False,
    )


# 业务意图：List provider-account cost versions.
@router.get(
    "/provider-accounts/{account_id}/cost-versions",
    response_model=ApiEnvelope[PageData[CostVersionRead]],
)
async def list_cost_versions(
    request: Request,
    account_id: int,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    List provider-account cost versions.

    分页列出供应商账户成本版本。

    业务用途：查看账户历史/当前成本合同版本。
    权限要求：登录且具备成本读角色；按企业隔离。
    关键参数：account_id 账户；enterprise_id 管理员选企业。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(current_user)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, enterprise_id)
        # 调用 _page 获取 data，供后续业务分支继续处理。
        data = await _page(
            db,
            ProviderAccountCostVersion,
            (
                ProviderAccountCostVersion.enterprise_id == owner,
                ProviderAccountCostVersion.provider_account_id == account_id,
            ),
            page=page,
            per_page=per_page,
            order_by=ProviderAccountCostVersion.version_no.desc(),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, data)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Create a draft cost version for an enterprise provider account.
@router.post(
    "/provider-accounts/{account_id}/cost-versions",
    response_model=ApiEnvelope[CostVersionRead],
)
async def create_cost_version(
    request: Request,
    account_id: int,
    body: CostVersionCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Create a draft cost version for an enterprise provider account.

    为企业供应商账户创建草稿成本版本。

    业务用途：配置 PAYG 计价合同草稿；订阅成本只能由订阅产品版本派生。
    权限要求：写角色（admin/enterprise_owner/finance_admin/operations_admin）。
    关键参数：cost_mode、pricing_strategy、settlement_currency、PAYG 费率字段。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 只使用已经通过请求模型校验的字段。
        payload = body.model_dump()
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, payload.get("enterprise_id"))
        # 调用 get 获取 account，供后续业务分支继续处理。
        account = await db.get(ProviderAccount, account_id)
        # 先校验账户属于目标企业，防止用可猜测的 account_id 跨租户写入成本版本。
        if account is None or account.scope != "enterprise" or account.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("enterprise_provider_account_required")
        # 调用 create_cost_version_draft 获取 model，供后续业务分支继续处理。
        model = await create_cost_version_draft(
            db,
            account=account,
            enterprise_id=owner,
            payload=payload,
            created_by_user_id=current_user.id,
        )
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：List dimension rate lines of a cost version.
@router.get(
    "/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines",
    response_model=ApiEnvelope[PageData[CostRateLineRead]],
)
async def list_cost_rate_lines(
    request: Request,
    account_id: int,
    version_id: int,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    List dimension rate lines of a cost version.

    列出成本版本的维度单价行。

    业务用途：查看 dimension_rates 策略明细。
    权限要求：成本读角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(current_user)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, enterprise_id)
        # 调用 get 获取 version，供后续业务分支继续处理。
        version = await db.get(ProviderAccountCostVersion, version_id)
        # rate-line 是版本子资源，父版本的企业和账户都必须与路径一致。
        if version is None or version.enterprise_id != owner or version.provider_account_id != account_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("provider_cost_version_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            await _page(
                db,
                ProviderAccountCostRateLine,
                (
                    ProviderAccountCostRateLine.enterprise_id == owner,
                    ProviderAccountCostRateLine.cost_version_id == version_id,
                ),
                page=page,
                per_page=per_page,
                order_by=ProviderAccountCostRateLine.id,
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Add a dimension rate line to a draft dimension_rates version.
@router.post(
    "/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines",
    response_model=ApiEnvelope[CostRateLineRead],
)
async def add_cost_rate_line(
    request: Request,
    account_id: int,
    version_id: int,
    body: CostRateLineCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Add a dimension rate line to a draft dimension_rates version.

    向草稿维度费率版本追加单价行。

    业务用途：配置 token/请求等维度结算单价。
    权限要求：写角色；版本须为 draft 且策略为 dimension_rates。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 只使用已经通过请求模型校验的字段。
        payload = body.model_dump()
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, payload.get("enterprise_id"))
        # 调用 get 获取 version，供后续业务分支继续处理。
        version = (
            await db.execute(
                select(ProviderAccountCostVersion)
                .where(ProviderAccountCostVersion.id == version_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        # 费率行只能追加到当前企业的 draft/dimension_rates 版本，发布版本保持不可变。
        if (
            version is None
            or version.enterprise_id != owner
            or version.provider_account_id != account_id
            or version.status != "draft"
            or version.pricing_strategy != "dimension_rates"
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("draft_dimension_cost_version_required")
        # 调用 create_cost_rate_line_in_transaction 获取 model，供后续业务分支继续处理。
        model = await create_cost_rate_line_in_transaction(
            db,
            version=version,
            enterprise_id=owner,
            payload=payload,
        )
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Publish a draft cost version to active.
@router.post(
    "/provider-accounts/{account_id}/cost-versions/{version_id}/publish",
    response_model=ApiEnvelope[CostVersionRead],
)
async def publish_cost_version(
    request: Request,
    account_id: int,
    version_id: int,
    supersede_active: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Publish a draft cost version to active.

    发布草稿成本版本为 active。

    业务用途：使合同生效；校验维度费率齐全、生效区间不重叠，订阅变更须贴合账单边界。
    权限要求：发布角色（admin/enterprise_owner/finance_admin）。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user, publish=True)
        # 调用 scalar_one_or_none 获取 version，供后续业务分支继续处理。
        version = (
            await db.execute(select(ProviderAccountCostVersion).where(ProviderAccountCostVersion.id == version_id))
        ).scalar_one_or_none()
        # 发布前锁住版本，避免并发发布绕过版本序列和生效合同约束。
        owner = _enterprise(current_user, int(version.enterprise_id) if version else None)
        # 根据 version is None or version.provider_account_id != account_id or version.enterpris… 选择对应业务分支。
        if version is None or version.provider_account_id != account_id or version.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("provider_cost_version_not_found", status_code=404)
        # 调用 publish_cost_version_draft 完成当前阶段的外部交互或状态处理。
        await publish_cost_version_draft(
            db,
            version=version,
            account_id=account_id,
            approved_by_user_id=current_user.id,
            supersede_active=supersede_active is True,
        )
        # 领域服务负责维度完整性、区间冲突及订阅边界等跨表不变量。
        await _commit_refresh(db, version)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(version))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：List enterprise FX rate versions.
@router.get(
    "/enterprise-fx-rate-versions",
    response_model=ApiEnvelope[PageData[FxVersionRead]],
)
async def list_fx_versions(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    status: str | None = Query(None, pattern="^(draft|published|retired)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    List enterprise FX rate versions.

    分页列出企业汇率版本。

    业务用途：管理结算币→本位币汇率合同。
    权限要求：成本读角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(current_user)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [EnterpriseFxRateVersion.enterprise_id == owner]
        # 根据 isinstance(status, str) 选择对应业务分支。
        if isinstance(status, str):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(EnterpriseFxRateVersion.status == status)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            await _page(
                db,
                EnterpriseFxRateVersion,
                tuple(conditions),
                page=page,
                per_page=per_page,
                order_by=EnterpriseFxRateVersion.id.desc(),
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Create a draft enterprise FX rate version.
@router.post(
    "/enterprise-fx-rate-versions",
    response_model=ApiEnvelope[FxVersionRead],
)
async def create_fx_version(
    request: Request,
    body: FxVersionCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Create a draft enterprise FX rate version.

    创建企业汇率草稿版本。

    业务用途：录入结算币兑本位币汇率；禁止同币种对。
    权限要求：写角色。
    关键参数：rate 正数汇率；from/to_currency；effective 区间。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 只使用已经通过请求模型校验的字段。
        payload = body.model_dump()
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, payload.get("enterprise_id"))
        # 准备 pair，作为当前流程的中间状态或输出数据。
        pair = (str(payload["from_currency"]).upper(), str(payload["to_currency"]).upper())
        # 货币代码在入口统一大写，后续版本号与重叠检查都按规范化币对进行。
        if pair[0] == pair[1]:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("same_currency_fx_version_forbidden")
        # 准备 version_no，作为当前流程的中间状态或输出数据。
        version_no = (
            await db.execute(
                select(func.coalesce(func.max(EnterpriseFxRateVersion.version_no), 0)).where(
                    EnterpriseFxRateVersion.enterprise_id == owner,
                    EnterpriseFxRateVersion.from_currency == pair[0],
                    EnterpriseFxRateVersion.to_currency == pair[1],
                )
            )
        ).scalar_one() + 1
        # version_no 在同一企业/币对内递增，供审计和快照引用，而不是全局递增。
        model = EnterpriseFxRateVersion(
            enterprise_id=owner,
            version_no=version_no,
            from_currency=pair[0],
            to_currency=pair[1],
            rate=decimal_value(payload["rate"], "rate", positive=True),
            source_type=str(payload["source_type"]),
            source_reference=payload.get("source_reference"),
            effective_from=_datetime(payload.get("effective_from"), "effective_from"),
            effective_to=_datetime(payload.get("effective_to"), "effective_to", required=False),
            status="draft",
            created_by_user_id=current_user.id,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(model)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Publish a draft FX version.
@router.post(
    "/enterprise-fx-rate-versions/{version_id}/publish",
    response_model=ApiEnvelope[FxVersionRead],
)
async def publish_fx_version(
    request: Request,
    version_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Publish a draft FX version.

    发布汇率草稿；校验同币对 published 生效区间不重叠。

    业务用途：使汇率在取数链路可用。
    权限要求：发布角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user, publish=True)
        # 调用 scalar_one_or_none 获取 model，供后续业务分支继续处理。
        model = (
            await db.execute(
                select(EnterpriseFxRateVersion).where(EnterpriseFxRateVersion.id == version_id).with_for_update()
            )
        ).scalar_one_or_none()
        # 发布锁定目标草稿，并将企业范围从已锁定记录反推出来。
        owner = _enterprise(current_user, int(model.enterprise_id) if model else None)
        # 根据 model is None or model.enterprise_id != owner or model.status != 'draft' 选择对应业务分支。
        if model is None or model.enterprise_id != owner or model.status != "draft":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("draft_enterprise_fx_version_required")
        # 调用 all 获取 others，供后续业务分支继续处理。
        others = (
            (
                await db.execute(
                    select(EnterpriseFxRateVersion)
                    .where(
                        EnterpriseFxRateVersion.id != model.id,
                        EnterpriseFxRateVersion.enterprise_id == owner,
                        EnterpriseFxRateVersion.from_currency == model.from_currency,
                        EnterpriseFxRateVersion.to_currency == model.to_currency,
                        EnterpriseFxRateVersion.status == "published",
                    )
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
        # 只有同企业、同方向且已发布的区间参与冲突判断；草稿可以并行准备。
        if any(
            (item.effective_to is None or model.effective_from < item.effective_to)
            and (model.effective_to is None or item.effective_from < model.effective_to)
            for item in others
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("enterprise_fx_effective_interval_overlap")
        # 发布通过后递增版本，读取方才能把该记录当作可用汇率快照。
        model.status = "published"
        # 准备 model.version，作为当前流程的中间状态或输出数据。
        model.version += 1
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(model))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：注册企业范围内的通用分页 GET 列表路由。
def _list_route(path: str, model: Any, order_by: Any, response_schema: Any | None = None):
    """注册企业范围内的通用分页 GET 列表路由。"""

    # 业务意图：通用企业范围分页列表端点（由 _list_route 动态注册）。
    async def endpoint(
        request: Request,
        enterprise_id: int | None = Query(None, gt=0),
        page: int = Query(1, ge=1),
        per_page: int = Query(50, ge=1, le=200),
        account_id: int | None = Query(None, gt=0),
        status: str | None = Query(None),
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> JSONResponse:
        """通用企业范围分页列表端点（由 _list_route 动态注册）。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
            _authorize_read(current_user)
            # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
            owner = _enterprise(current_user, enterprise_id)
            # 准备 conditions，作为当前流程的中间状态或输出数据。
            conditions = [model.enterprise_id == owner]
            # 根据 isinstance(account_id, int) 选择对应业务分支。
            if isinstance(account_id, int):
                # 调用 getattr 获取 account_column，供后续业务分支继续处理。
                account_column = getattr(model, "provider_account_id", None)
                # 根据 account_column is None 选择对应业务分支。
                if account_column is None:
                    # 调用 getattr 获取 account_column，供后续业务分支继续处理。
                    account_column = getattr(model, "account_id", None)
                # 根据 account_column is not None 选择对应业务分支。
                if account_column is not None:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    conditions.append(account_column == account_id)
            # 根据 isinstance(status, str) and hasattr(model, 'status') 选择对应业务分支。
            if isinstance(status, str) and hasattr(model, "status"):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                conditions.append(model.status == status)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _response(
                request,
                await _page(
                    db,
                    model,
                    tuple(conditions),
                    page=page,
                    per_page=per_page,
                    order_by=order_by,
                ),
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as error:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _error(request, error)

    # 准备 endpoint.__name__，作为当前流程的中间状态或输出数据。
    endpoint.__name__ = f"list_{model.__tablename__}"
    # 调用 add_api_route 完成当前阶段的外部交互或状态处理。
    router.add_api_route(
        path,
        endpoint,
        methods=["GET"],
        response_model=(
            ApiEnvelope.__class_getitem__(cast(type, PageData.__class_getitem__(response_schema)))
            if response_schema
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        ),
    )


# 调用 _list_route 完成当前阶段的外部交互或状态处理。
_list_route(
    "/cost-versions",
    ProviderAccountCostVersion,
    ProviderAccountCostVersion.id.desc(),
    CostVersionRead,
)
# 调用 _list_route 完成当前阶段的外部交互或状态处理。
_list_route(
    "/subscription-billing-cycles",
    SubscriptionBillingCycle,
    SubscriptionBillingCycle.id.desc(),
    SubscriptionCycleRead,
)
# 调用 _list_route 完成当前阶段的外部交互或状态处理。
_list_route(
    "/subscription-cost-periods",
    SubscriptionCostPeriod,
    SubscriptionCostPeriod.id.desc(),
    SubscriptionCostPeriodRead,
)
# 调用 _list_route 完成当前阶段的外部交互或状态处理。
_list_route("/usage-cost-entries", UsageCostEntry, UsageCostEntry.id.desc(), UsageCostEntryRead)
# 调用 _list_route 完成当前阶段的外部交互或状态处理。
_list_route(
    "/financial-budget-periods",
    FinancialBudgetPeriod,
    FinancialBudgetPeriod.id.desc(),
    FinancialBudgetRead,
)
# 调用 _list_route 完成当前阶段的外部交互或状态处理。
_list_route(
    "/provider-statement-items",
    ProviderStatementItem,
    ProviderStatementItem.id.desc(),
    ProviderStatementItemRead,
)


# 业务意图：List reconciliation batches with optional filters.
@router.get(
    "/reconciliation-batches",
    response_model=ApiEnvelope[PageData[ReconciliationBatchRead]],
)
async def list_reconciliation_batches(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    status: str | None = Query(None),
    source: str | None = Query(None),
    provider_id: int | None = Query(None, gt=0),
    account_id: int | None = Query(None, gt=0),
    start_at: AwareDatetime | None = Query(None),
    end_at: AwareDatetime | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    List reconciliation batches with optional filters.

    分页查询对账批次。

    业务用途：查看上游账单对账批次进度。
    权限要求：成本读角色。
    关键参数：status/source/provider_id/account_id/start_at/end_at 过滤。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(current_user)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [ReconciliationBatch.enterprise_id == owner]
        # 过滤条件按请求逐项追加，所有查询都复用这份列表以维持租户与筛选口径一致。
        for column, value in (
            (ReconciliationBatch.status, status),
            (ReconciliationBatch.source, source),
            (ReconciliationBatch.provider_id, provider_id),
            (ReconciliationBatch.account_id, account_id),
        ):
            # 根据 value is not None 选择对应业务分支。
            if value is not None:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                conditions.append(column == value)
        # 根据 start_at is not None 选择对应业务分支。
        if start_at is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ReconciliationBatch.started_at >= _db_time(start_at))
        # 根据 end_at is not None 选择对应业务分支。
        if end_at is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ReconciliationBatch.started_at <= _db_time(end_at))
        # count 与分页查询使用相同条件；started_at 加 id 保证同一时间戳下翻页顺序稳定。
        total = int(await db.scalar(select(func.count()).select_from(ReconciliationBatch).where(*conditions)) or 0)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(ReconciliationBatch)
                    .where(*conditions)
                    .order_by(ReconciliationBatch.started_at.desc(), ReconciliationBatch.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            {
                "items": [_public(row) for row in rows],
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：List matches in a reconciliation batch.
@router.get(
    "/reconciliation/batches/{batch_id}/matches",
    response_model=ApiEnvelope[PageData[ReconciliationMatchRead]],
)
async def list_reconciliation_matches(
    batch_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    status: str | None = Query(None),
    match_quality: str | None = Query(None),
    difference_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    List matches in a reconciliation batch.

    分页查询批次内匹配行，可按差异类型过滤。

    业务用途：审查账单与用量/分录的匹配与差额。
    权限要求：成本读角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(current_user)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, enterprise_id)
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [
            ReconciliationMatch.enterprise_id == owner,
            ReconciliationMatch.batch_id == batch_id,
        ]
        # 根据 status is not None 选择对应业务分支。
        if status is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ReconciliationMatch.status == status)
        # 根据 match_quality is not None 选择对应业务分支。
        if match_quality is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ReconciliationMatch.match_quality == match_quality)
        # 根据 difference_type is not None 选择对应业务分支。
        if difference_type is not None:
            # 对外允许枚举值，先规范化再入 SQL，避免把任意字符串当作差异类型持久化。
            try:
                # 准备 normalized_difference_type，作为当前流程的中间状态或输出数据。
                normalized_difference_type = ReconciliationDifferenceType(difference_type).value
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("reconciliation_difference_type_invalid", status_code=400) from exc
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ReconciliationMatch.difference_type == normalized_difference_type)
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(await db.scalar(select(func.count()).select_from(ReconciliationMatch).where(*conditions)) or 0)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(ReconciliationMatch)
                    .where(*conditions)
                    .order_by(ReconciliationMatch.id.desc())
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 匹配行的证据快照由公开转换器补出本位币差额，避免直接暴露内部快照结构。
        return _response(
            request,
            {
                "items": [_reconciliation_match_public(row) for row in rows],
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Return recognized cost overview from immutable ledger.
@router.get("/costs/overview", response_model=ApiEnvelope[CostOverviewRead])
async def costs_overview(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Return recognized cost overview from immutable ledger.

    返回企业已确认成本总览（仅来自不可变台账净值）。

    业务用途：财务看板汇总 debit/credit/recognized。
    权限要求：成本读角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(current_user)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, enterprise_id)
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            await db.execute(
                select(UsageCostEntry.direction, func.sum(UsageCostEntry.base_amount))
                .where(UsageCostEntry.enterprise_id == owner)
                .group_by(UsageCostEntry.direction)
            )
        ).all()
        # 准备 totals，作为当前流程的中间状态或输出数据。
        totals = {direction: Decimal(amount) for direction, amount in rows}
        # Only immutable ledger entries contribute to the formal total.
        return _response(
            request,
            {
                "debit_base_cost": totals.get("debit", Decimal("0")),
                "credit_base_cost": totals.get("credit", Decimal("0")),
                "recognized_base_cost": totals.get("debit", Decimal("0")) - totals.get("credit", Decimal("0")),
                "source": "usage_cost_entries_net",
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Create a draft financial budget period.
@router.post(
    "/financial-budget-periods",
    response_model=ApiEnvelope[FinancialBudgetRead],
)
async def create_financial_budget(
    request: Request,
    body: FinancialBudgetCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Create a draft financial budget period.

    创建财务预算草稿期间。

    业务用途：按企业/部门/项目规划本位币预算与预警比例。
    权限要求：写角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # owner 必须来自既有鉴权范围；写入服务随后复验完整输入并验证主体归属。
        payload = body.model_dump(exclude_unset=True)
        owner = _enterprise(current_user, payload.get("enterprise_id"))
        model = await create_financial_budget_draft(
            db,
            enterprise_id=owner,
            actor_user_id=current_user.id,
            payload=payload,
        )
        # 将 _response、request、_public、model 交还调用方，作为 create_financial_budget 的处理结果
        return _response(request, _public(model), status_code=201)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except CostingError as error:
        # 已知输入、归属和约束错误继续使用成本域结构化响应与请求语言。
        return _error(request, error)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 此路径的未知异常也不进入通用 str(error) 兜底，避免数据库信息外泄。
        logging.getLogger(__name__).exception("financial_budget_create_failed")
        # 将 _error、request、CostingError 交还调用方，作为 create_financial_budget 的处理结果
        return _error(request, CostingError("financial_budget_create_failed", status_code=500))


# 业务意图：Approve a draft budget to active.
@router.put("/financial-budget-periods/{budget_id}/warning-source", response_model=ApiEnvelope[FinancialBudgetRead])
async def confirm_budget_warning_source(
    budget_id: int,
    body: BudgetWarningSource,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Let finance resolve a saved 80% threshold whose provenance was not recorded."""
    try:
        _authorize(current_user, publish=True)
        owner = _enterprise(current_user, None)
        enterprise = await db.get(Enterprise, owner, with_for_update=True, populate_existing=True)
        budget = await db.scalar(
            select(FinancialBudgetPeriod)
            .where(
                FinancialBudgetPeriod.enterprise_id == owner,
                FinancialBudgetPeriod.id == budget_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if budget is None or enterprise is None:
            raise CostingError("financial_budget_not_found", status_code=404)
        if budget.status == "closed" or source_of(budget, enterprise.config) != "unconfirmed":
            raise CostingError("financial_budget_threshold_already_set")
        set_source(enterprise, budget_id, body.source)
        budget.version += 1
        await _commit_refresh(db, budget)
        return _response(request, {**_public(budget), "warning_source": body.source})
    except Exception as error:
        return _error(request, error)


@router.post(
    "/financial-budget-periods/{budget_id}/approve",
    response_model=ApiEnvelope[FinancialBudgetRead],
)
async def approve_financial_budget(
    budget_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Approve a draft budget to active.

    审批预算草稿为 active；同 scope 期间不可重叠。

    业务用途：启用预算控制。
    权限要求：发布角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user, publish=True)
        # 调用 scalar_one_or_none 获取 budget，供后续业务分支继续处理。
        budget = (
            await db.execute(
                select(FinancialBudgetPeriod).where(FinancialBudgetPeriod.id == budget_id).with_for_update()
            )
        ).scalar_one_or_none()
        # 锁住预算行后再检查状态与重叠，避免两个审批请求同时激活冲突期间。
        owner = _enterprise(current_user, int(budget.enterprise_id) if budget else None)
        # 根据 budget is None or budget.enterprise_id != owner 选择对应业务分支。
        if budget is None or budget.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("financial_budget_not_found", status_code=404)
        # 根据 budget.status != 'draft' 选择对应业务分支。
        if budget.status != "draft":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("draft_financial_budget_required")
        # 调用 all 获取 active，供后续业务分支继续处理。
        active = (
            (
                await db.execute(
                    select(FinancialBudgetPeriod)
                    .where(
                        FinancialBudgetPeriod.id != budget.id,
                        FinancialBudgetPeriod.enterprise_id == owner,
                        FinancialBudgetPeriod.scope_key == budget.scope_key,
                        FinancialBudgetPeriod.status == "active",
                    )
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
        # 只比较同企业、同 scope 的 active 预算；草稿可先并行编制，审批时才占用期间。
        if any(item.period_start < budget.period_end and budget.period_start < item.period_end for item in active):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("financial_budget_period_overlap")
        # 准备 budget.status，作为当前流程的中间状态或输出数据。
        budget.status = "active"
        # 准备 budget.approved_by_user_id，作为当前流程的中间状态或输出数据。
        budget.approved_by_user_id = current_user.id
        # 准备 budget.version，作为当前流程的中间状态或输出数据。
        budget.version += 1
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, budget)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(budget))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Close an active budget period.
@router.post(
    "/financial-budget-periods/{budget_id}/close",
    response_model=ApiEnvelope[FinancialBudgetRead],
)
async def close_financial_budget(
    budget_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Close an active budget period.

    关闭 active 预算期间。

    业务用途：结束预算窗口。
    权限要求：发布角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user, publish=True)
        # 调用 scalar_one_or_none 获取 budget，供后续业务分支继续处理。
        budget = (
            await db.execute(
                select(FinancialBudgetPeriod).where(FinancialBudgetPeriod.id == budget_id).with_for_update()
            )
        ).scalar_one_or_none()
        # 关闭动作同样加行锁并要求 active，保证预算生命周期不会跳过审批阶段。
        owner = _enterprise(current_user, int(budget.enterprise_id) if budget else None)
        # 根据 budget is None or budget.enterprise_id != owner 选择对应业务分支。
        if budget is None or budget.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("financial_budget_not_found", status_code=404)
        # 根据 budget.status != 'active' 选择对应业务分支。
        if budget.status != "active":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("active_financial_budget_required")
        # 准备 budget.status，作为当前流程的中间状态或输出数据。
        budget.status = "closed"
        # 准备 budget.version，作为当前流程的中间状态或输出数据。
        budget.version += 1
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, budget)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(budget))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Request or retry subscription cycle closing.
@router.post("/subscription-billing-cycles/{cycle_id}/close")
@router.post("/subscription-billing-cycles/{cycle_id}/retry")
async def request_cycle_close(
    request: Request,
    cycle_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Request or retry subscription cycle closing.

    请求/重试订阅计费周期关账（状态置 closing）。

    业务用途：触发后台分摊关账；已 closed 直接返回。
    权限要求：发布角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user, publish=True)
        # 调用 scalar_one_or_none 获取 cycle，供后续业务分支继续处理。
        cycle = (
            await db.execute(
                select(SubscriptionBillingCycle).where(SubscriptionBillingCycle.id == cycle_id).with_for_update()
            )
        ).scalar_one_or_none()
        # close 与 retry 共用入口和状态机，retry 只允许从失败/未完成状态重新进入 closing。
        owner = _enterprise(current_user, int(cycle.enterprise_id) if cycle else None)
        # 根据 cycle is None or cycle.enterprise_id != owner 选择对应业务分支。
        if cycle is None or cycle.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_cycle_not_found", status_code=404)
        # 根据 cycle.status == 'closed' 选择对应业务分支。
        if cycle.status == "closed":
            # 已关账是幂等成功，重试请求无需重复推进版本或触发副作用。
            return _response(request, _public(cycle))
        # 根据 cycle.status not in {'ready', 'closing', 'failed'} 选择对应业务分支。
        if cycle.status not in {"ready", "closing", "failed"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_cycle_not_ready")
        # 准备 cycle.status，作为当前流程的中间状态或输出数据。
        cycle.status = "closing"
        # 具体分摊由后台 worker 执行，接口只登记发起人并发布 closing 信号。
        cycle.closed_by_user_id = current_user.id
        # 准备 cycle.version，作为当前流程的中间状态或输出数据。
        cycle.version += 1
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, cycle)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(cycle), status_code=202)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Ingest a provider statement item.
@router.post("/provider-statement-items")
async def create_statement_item(
    request: Request,
    body: ProviderStatementItemCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Ingest a provider statement item.

    录入上游账单明细项。

    业务用途：对账输入与 statement_only 成本确认来源。
    权限要求：写角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 只使用已经通过请求模型校验的字段。
        payload = body.model_dump()
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, payload.get("enterprise_id"))
        # 与应用调整共用批次锁，避免关账过程中插入尚未处理的新明细。
        batch = (
            await db.execute(
                select(ReconciliationBatch)
                .where(
                    ReconciliationBatch.id == payload["batch_id"],
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 根据 batch is None or (batch.enterprise_id, batch.provider_id, batch.account_id) != (o… 选择对应业务分支。
        if batch is None or (batch.enterprise_id, batch.provider_id, batch.account_id) != (
            owner,
            payload["provider_id"],
            payload["account_id"],
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("statement_batch_account_mismatch")
        # 根据 batch.status in {'completed', 'cancelled'} 选择对应业务分支。
        if batch.status in {"completed", "cancelled"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_batch_closed")
        # 调用 dict 获取 redacted，供后续业务分支继续处理。
        redacted = dict(payload.get("payload_redacted") or {})
        # 根据 payload.get('amount_basis') is not None 选择对应业务分支。
        if payload.get("amount_basis") is not None:
            # 准备 redacted['amount_basis']，作为当前流程的中间状态或输出数据。
            redacted["amount_basis"] = payload["amount_basis"]
        # 调用 ProviderStatementItem 获取 model，供后续业务分支继续处理。
        model = ProviderStatementItem(
            enterprise_id=owner,
            batch_id=int(payload["batch_id"]),
            provider_id=int(payload["provider_id"]),
            account_id=int(payload["account_id"]),
            external_id=str(payload["external_id"]),
            item_kind=str(payload["item_kind"]),
            period_start=_datetime(payload.get("period_start"), "period_start"),
            period_end=_datetime(payload.get("period_end"), "period_end"),
            upstream_usage=payload.get("upstream_usage"),
            input_tokens=payload.get("input_tokens"),
            output_tokens=payload.get("output_tokens"),
            cache_read_tokens=payload.get("cache_read_tokens"),
            cache_creation_tokens=payload.get("cache_creation_tokens"),
            reasoning_tokens=payload.get("reasoning_tokens"),
            upstream_amount=payload.get("upstream_amount"),
            currency=payload.get("currency"),
            source=str(payload["source"]),
            source_reference=payload.get("source_reference"),
            raw_hash=str(payload["raw_hash"]),
            payload_redacted=redacted or None,
            evidence_quality=str(payload.get("evidence_quality") or "pending"),
            observed_at=_datetime(payload.get("observed_at"), "observed_at"),
            confirmed_at=_datetime(payload.get("confirmed_at"), "confirmed_at", required=False),
            ingested_at=_db_time(_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(model)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Create a reconciliation batch.
@router.post(
    "/reconciliation-batches",
    response_model=ApiEnvelope[ReconciliationBatchRead],
)
async def create_reconciliation_batch(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Create a reconciliation batch.

    创建对账批次壳记录。

    业务用途：组织一批上游账单匹配作业。
    权限要求：写角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, body.get("enterprise_id"))
        # batch_key 允许上游重放时沿用稳定标识；未提供时才生成新的批次壳。
        model = ReconciliationBatch(
            enterprise_id=owner,
            batch_key=str(body.get("batch_key") or uuid.uuid4().hex),
            provider_id=int(body["provider_id"]),
            account_id=int(body["account_id"]),
            source=str(body["source"]),
            source_reference=body.get("source_reference"),
            input_watermark=str(body["input_watermark"]),
            matcher_rule_version=str(body.get("matcher_rule_version") or "cost-match-v1"),
            period_start=_datetime(body.get("period_start"), "period_start"),
            period_end=_datetime(body.get("period_end"), "period_end"),
            status="pending",
            # 批次创建只登记待处理状态，匹配器完成后再推进生命周期。
            started_at=_db_time(_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(model)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Record a reconciliation match line.
@router.post(
    "/reconciliation/batches/{batch_id}/match",
    response_model=ApiEnvelope[ReconciliationMatchRead],
)
async def match_reconciliation_batch(
    request: Request,
    batch_id: int,
    body: ReconciliationMatchCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Record a reconciliation match line.

    记录对账匹配行（可含差异类型与本位币差额证据）。

    业务用途：固化账单与用量/成本分录的匹配结果。
    权限要求：写角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 scalar_one_or_none 获取 batch，供后续业务分支继续处理。
        batch = (
            await db.execute(
                select(ReconciliationBatch)
                .where(
                    ReconciliationBatch.id == batch_id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 先用批次所属企业确定写入范围，匹配行不能脱离合法的批次父记录存在。
        owner = _enterprise(current_user, int(batch.enterprise_id) if batch else None)
        # 根据 batch is None or batch.enterprise_id != owner 选择对应业务分支。
        if batch is None or batch.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_batch_not_found", status_code=404)
        # 根据 batch.status in {'completed', 'cancelled'} 选择对应业务分支。
        if batch.status in {"completed", "cancelled"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_batch_closed")
        # 调用 dict 获取 evidence，供后续业务分支继续处理。
        evidence = dict(body.evidence_snapshot)
        # 根据 'settlement_spec' in evidence or 'settlement_plan' in evidence 选择对应业务分支。
        if "settlement_spec" in evidence or "settlement_plan" in evidence:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_preview_required")
        # 差额同时保留在证据快照中，确保公开读取与审计重放不依赖易变的派生字段。
        if body.base_currency_difference is not None:
            # 准备 evidence['base_currency_difference']，作为当前流程的中间状态或输出数据。
            evidence["base_currency_difference"] = body.base_currency_difference
        # 调用 ReconciliationMatch 获取 model，供后续业务分支继续处理。
        model = ReconciliationMatch(
            enterprise_id=owner,
            batch_id=batch_id,
            match_key=body.match_key or uuid.uuid4().hex,
            statement_item_id=body.statement_item_id,
            usage_record_id=body.usage_record_id,
            usage_cost_entry_id=body.usage_cost_entry_id,
            supersedes_match_id=body.supersedes_match_id,
            matcher_rule_version=batch.matcher_rule_version,
            match_quality=body.match_quality,
            status=body.status,
            allocation_scope=body.allocation_scope,
            matched_tokens=body.matched_tokens,
            matched_amount=body.matched_amount,
            discrepancy=body.discrepancy,
            currency=body.currency,
            difference_type=body.difference_type,
            note=body.note,
            evidence_snapshot=evidence,
            matched_at=_db_time(_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(model)
        # 调用 _commit 完成当前阶段的外部交互或状态处理。
        await _commit(db)
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _reconciliation_match_public(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：Append confirmed statement differences and complete the batch atomically.
@router.post(
    "/reconciliation/batches/{batch_id}/apply-cost-adjustments",
    response_model=ApiEnvelope[ReconciliationBatchRead],
)
async def apply_reconciliation_adjustments(
    request: Request,
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    Append confirmed statement differences and complete the batch atomically.

    追加已确认账单的净差异，更新投影，并在同一事务中完成批次。

    业务用途：结束对账作业生命周期。
    权限要求：发布角色。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user, publish=True)
        # 调用 scalar_one_or_none 获取 batch，供后续业务分支继续处理。
        batch = (
            await db.execute(select(ReconciliationBatch).where(ReconciliationBatch.id == batch_id).with_for_update())
        ).scalar_one_or_none()
        # 结算操作锁住批次并统一写入完成时间/版本，防止并发调整重复关闭。
        owner = _enterprise(current_user, int(batch.enterprise_id) if batch else None)
        # 根据 batch is None or batch.enterprise_id != owner 选择对应业务分支。
        if batch is None or batch.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_batch_not_found", status_code=404)
        # 调用 apply_statement_adjustments 完成当前阶段的外部交互或状态处理。
        await apply_statement_adjustments(db, batch, approved_by_user_id=current_user.id)
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, batch)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _public(batch))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：预览完整账单的分摊和净差额，释放读事务锁，不写成本。
@router.post(
    "/reconciliation/batches/{batch_id}/settlement-preview",
    response_model=ApiEnvelope[StatementSettlementPreviewRead],
)
async def preview_bill_settlement(
    request: Request,
    batch_id: int,
    body: StatementSettlementCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """预览完整账单的分摊和净差额，释放读事务锁，不写成本。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user)
        # 调用 get 获取 batch，供后续业务分支继续处理。
        batch = await db.get(ReconciliationBatch, batch_id)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, batch.enterprise_id if batch else None)
        # 根据 batch is None or batch.enterprise_id != owner 选择对应业务分支。
        if batch is None or batch.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_batch_not_found", status_code=404)
        # 调用 preview_statement_settlement 获取 plan，供后续业务分支继续处理。
        plan = await preview_statement_settlement(db, batch, body)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, plan)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()


# 业务意图：按合法批次分页读取原始账单，供中断后恢复预览和确认。
@router.get(
    "/reconciliation/batches/{batch_id}/statement-items",
    response_model=ApiEnvelope[PageData[ProviderStatementItemRead]],
)
async def list_batch_statement_items(
    request: Request,
    batch_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按合法批次分页读取原始账单，供中断后恢复预览和确认。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize_read 完成当前阶段的外部交互或状态处理。
        _authorize_read(current_user)
        # 调用 get 获取 batch，供后续业务分支继续处理。
        batch = await db.get(ReconciliationBatch, batch_id)
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, batch.enterprise_id if batch else None)
        # 根据 batch is None or batch.enterprise_id != owner 选择对应业务分支。
        if batch is None or batch.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_batch_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(
            request,
            await _page(
                db,
                ProviderStatementItem,
                (ProviderStatementItem.enterprise_id == owner, ProviderStatementItem.batch_id == batch_id),
                page=page,
                per_page=per_page,
                order_by=ProviderStatementItem.id,
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 业务意图：发布角色确认所审阅的总额快照；实际记账仍由应用调整入口统一提交。
@router.post(
    "/reconciliation/batches/{batch_id}/settlement-match",
    response_model=ApiEnvelope[ReconciliationMatchRead],
)
async def confirm_bill_settlement(
    request: Request,
    batch_id: int,
    body: StatementSettlementCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """发布角色确认所审阅的总额快照；实际记账仍由应用调整入口统一提交。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _authorize 完成当前阶段的外部交互或状态处理。
        _authorize(current_user, publish=True)
        # 调用 scalar 获取 batch，供后续业务分支继续处理。
        batch = await db.scalar(
            select(ReconciliationBatch)
            .where(
                ReconciliationBatch.id == batch_id,
            )
            .with_for_update()
        )
        # 调用 _enterprise 获取 owner，供后续业务分支继续处理。
        owner = _enterprise(current_user, batch.enterprise_id if batch else None)
        # 根据 batch is None or batch.enterprise_id != owner 选择对应业务分支。
        if batch is None or batch.enterprise_id != owner:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_batch_not_found", status_code=404)
        # 调用 preview_statement_settlement 获取 plan，供后续业务分支继续处理。
        plan = await preview_statement_settlement(db, batch, body)
        # 根据 body.expected_plan_hash != plan['plan_hash'] 选择对应业务分支。
        if body.expected_plan_hash != plan["plan_hash"]:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_plan_changed")
        # 准备 match_key，作为当前流程的中间状态或输出数据。
        match_key = plan["plan_hash"]
        # 调用 scalar 获取 existing，供后续业务分支继续处理。
        existing = await db.scalar(
            select(ReconciliationMatch).where(
                ReconciliationMatch.enterprise_id == owner,
                ReconciliationMatch.match_key == match_key,
            )
        )
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _response(request, _reconciliation_match_public(existing))
        # 调用 ReconciliationMatch 获取 model，供后续业务分支继续处理。
        model = ReconciliationMatch(
            enterprise_id=owner,
            batch_id=batch_id,
            match_key=match_key,
            statement_item_id=body.statement_item_id,
            matcher_rule_version=plan["formula_version"],
            match_quality="exact",
            status="confirmed",
            allocation_scope="period",
            difference_type=body.difference_type,
            currency=plan["settlement_currency"],
            matched_amount=plan["confirmed_settlement"],
            discrepancy=plan["settlement_difference"],
            evidence_snapshot={
                "settlement_spec": body.model_dump(mode="json", exclude={"expected_plan_hash"}),
                "settlement_plan": plan,
                "base_currency_difference": plan["base_currency_difference"],
            },
            matched_at=_db_time(_now()),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(model)
        # 调用 _commit_refresh 完成当前阶段的外部交互或状态处理。
        await _commit_refresh(db, model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _response(request, _reconciliation_match_public(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as error:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, error)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
