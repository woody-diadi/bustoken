"""Platform rate metadata and enterprise QUOTA-EQ catalog HTTP APIs."""

# 模块说明：实现 rate_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 公共元数据和目录管理共用 UTC、摘要及分页类型，不保留旧价格解析依赖。
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 rate_api 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 rate_api 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 模型过滤在 SQL 分页前执行，目录排序优先保留企业当前发布版本。
from sqlalchemy import case, func, select, true

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.collections，避免在本模块复制其规则
from app.domains.accounting.collections import CollectionService, CollectionSourcePreview, CollectionWrite

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingError,
    utc_datetime,
)

# 原价写入统一进入事务服务；API 负责租户/动作权限与提交回滚边界。
from app.domains.accounting.model_prices import ModelPriceService, PriceImport, PriceImportResult

# 复用共享边界 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import cache as models_dev_cache

# 复用共享边界 app.domains.accounting.models_dev，避免在本模块复制其规则
from app.domains.accounting.models_dev import page_models

# 复用共享边界 app.domains.accounting.models_dev_import，避免在本模块复制其规则
from app.domains.accounting.models_dev_import import ModelsDevImport, ModelsDevImportService

# 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用共享边界 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import PricingRuleAdminError

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import (
    CollectionAlias,
    ModelCollection,
    QuotaEqModelRate,
    QuotaEqRateCatalog,
)

# 复用共享边界 app.domains.accounting.rate_schemas，避免在本模块复制其规则
from app.domains.accounting.rate_schemas import (
    ApiEnvelope,
    CatalogRateRead,
    PageData,
    QuotaEqSettingsRead,
    RateCatalogCreate,
    RateCatalogRead,
)

# 复用共享边界 app.domains.accounting.valuation_service，避免在本模块复制其规则
from app.domains.accounting.valuation_service import QuotaEqValuationService, ValuationConfigurationError

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import (
    ApiBoundaryError,
    commit,
    error_response,
    positive_int,
    public_model,
    response,
    utc_now,
)

# Enterprise peak/off-peak rules inherit the enterprise business calendar.
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import role_has_capability


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["QUOTA-EQ Catalog"])

# 准备 _RATE_ERROR_STATUS，作为当前流程的中间状态或输出数据。
_RATE_ERROR_STATUS = {
    "quota_eq_currency_mismatch": 409,
    "enterprise_scope_required": 400,
    "enterprise_scope_forbidden": 403,
    "quota_eq_catalog_not_found": 404,
    "quota_eq_catalog_effective_interval_overlap": 409,
    "quota_eq_catalog_enterprise_mismatch": 409,
    "quota_eq_rate_catalog_unavailable": 503,
    "rate_catalog_draft_forbidden": 403,
    "rate_catalog_publish_forbidden": 403,
}


# 业务意图：费率发布业务错误。
class RatePublicationError(RuntimeError):
    """费率发布业务错误。"""

    # 业务意图：保存发布错误码。
    def __init__(self, code: str) -> None:
        """保存发布错误码。"""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：Freeze the current database conversion version when drafting a rate.


# 业务意图：Expose the current database valuation policy to authenticated users.
@router.get("/quota-eq-settings", response_model=ApiEnvelope[QuotaEqSettingsRead])
async def read_quota_eq_settings(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Expose the current database valuation policy to authenticated users."""

    # 清理不再需要的状态或资源，避免残留影响后续流程。
    del current_user
    # 调用 QuotaEqValuationService 获取 service，供后续业务分支继续处理。
    service = QuotaEqValuationService(db)
    # 调用 policy 获取 policy，供后续业务分支继续处理。
    policy = await service.policy()
    # 准备 rates，作为当前流程的中间状态或输出数据。
    rates: dict[str, str] = {policy.quota_eq_currency: "1"}
    # 当前 QUOTA-EQ 币种固定为 1，其余支持币种尽力读取官方汇率。
    for currency in {"CNY", "USD"} - {policy.quota_eq_currency}:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 resolve 获取 resolved，供后续业务分支继续处理。
            resolved = await service.resolve(currency, at=utc_now())
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 根据当前条件调整循环控制流。
            continue
        # 调用 format 获取 rates[currency]，供后续业务分支继续处理。
        rates[currency] = format(resolved.rate, "f")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(
        request,
        {
            "quota_eq_currency": policy.quota_eq_currency,
            "static_rates": rates,
        },
    )


# 业务意图：Built-in-role principal for system-wide rate metadata writes.
@dataclass(frozen=True)
class EnterpriseRateCatalogPrincipal:
    """Built-in-role principal fixed to one enterprise catalog scope."""

    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 builtin_role，作为当前流程的中间状态或输出数据。
    builtin_role: str

    # 业务意图：校验主体字段。
    def __post_init__(self) -> None:
        """校验主体字段。"""
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.user_id, "user_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.enterprise_id, "enterprise_id")
        # 根据 not isinstance(self.builtin_role, str) or not self.builtin_role.strip() 选择对应业务分支。
        if not isinstance(self.builtin_role, str) or not self.builtin_role.strip():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("invalid_request", "builtin_role is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "builtin_role", self.builtin_role.strip())

    # 业务意图：Return whether the built-in role may view enterprise catalogs.
    @property
    def can_view(self) -> bool:
        """Return whether the built-in role may view enterprise catalogs."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return role_has_capability(self.builtin_role, "rate_catalog:view")

    # 业务意图：Return whether the built-in role may draft enterprise catalogs.
    @property
    def can_draft(self) -> bool:
        """Return whether the built-in role may draft enterprise catalogs."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.builtin_role != "admin" and role_has_capability(self.builtin_role, "rate_catalog:draft")

    # 业务意图：Return whether the built-in role may publish enterprise catalogs.
    @property
    def can_publish(self) -> bool:
        """Return whether the built-in role may publish enterprise catalogs."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.builtin_role != "admin" and role_has_capability(self.builtin_role, "rate_catalog:publish")


# 业务意图：Build a catalog principal without consulting custom role codes.
def enterprise_catalog_principal(
    user: User,
    enterprise_id: int,
) -> EnterpriseRateCatalogPrincipal:
    """Build a catalog principal without consulting custom role codes."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return EnterpriseRateCatalogPrincipal(
        user_id=positive_int(user.id, "user_id"),
        enterprise_id=positive_int(enterprise_id, "enterprise_id"),
        builtin_role=str(getattr(user, "role", "")),
    )


# 业务意图：Resolve the fixed catalog enterprise for an authenticated user.
def resolve_catalog_enterprise_id(user: User, requested: int | None) -> int:
    """Resolve the fixed catalog enterprise for an authenticated user."""
    # 调用 getattr 获取 own，供后续业务分支继续处理。
    own = getattr(user, "enterprise_id", None)
    # 管理员必须显式选择目标企业；普通用户只能访问自己的企业目录。
    if getattr(user, "is_admin", lambda: False)():
        # 根据 requested is None 选择对应业务分支。
        if requested is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("enterprise_scope_required", status_code=400)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return positive_int(requested, "enterprise_id")
    # 根据 own is None 选择对应业务分支。
    if own is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("enterprise_scope_required", status_code=400)
    # 调用 positive_int 获取 own_id，供后续业务分支继续处理。
    own_id = positive_int(own, "enterprise_id")
    # 根据 requested is not None and positive_int(requested, 'enterprise_id') != own_id 选择对应业务分支。
    if requested is not None and positive_int(requested, "enterprise_id") != own_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("enterprise_scope_forbidden", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return own_id


# 业务意图：datetime 转 DB naive。
def _db_time(value: datetime) -> datetime:
    """datetime 转 DB naive。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return utc_datetime(value, "published_at").astimezone(UTC).replace(tzinfo=None)


# 业务意图：Keep direct service tests compatible while FastAPI owns HTTP validation.
def _payload(body: Any, *, json_mode: bool = False) -> dict[str, Any]:
    """
    Keep direct service tests compatible while FastAPI owns HTTP validation.

    构造统一 API 响应载荷。
    """
    # Pydantic 请求和直接 service 测试都归一化为普通 dict，后续 checksum 使用同一输入形态。
    if hasattr(body, "model_dump"):
        # 调用 model_dump 获取 payload，供后续业务分支继续处理。
        payload = body.model_dump(mode="json" if json_mode else "python")
        # 根据 isinstance(payload, dict) 选择对应业务分支。
        if isinstance(payload, dict):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return payload
        # 显式终止当前流程并向上层传递可识别的错误。
        raise TypeError("model_dump must return a dict")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return dict(body)


# 业务意图：DB naive 标为 UTC。
def _utc_time(value: datetime) -> datetime:
    """DB naive 标为 UTC。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：判断两个生效区间是否重叠（防重复发布）.
def _intervals_overlap(
    left_start: datetime,
    left_end: datetime | None,
    right_start: datetime,
    right_end: datetime | None,
) -> bool:
    """判断两个生效区间是否重叠（防重复发布）."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (left_end is None or right_start < left_end) and (right_end is None or left_start < right_end)


# 业务意图：校验单条峰谷系数：零长窗口、时区合法性与正系数。


# 业务意图：同一目录/模型分组必须统一时区且窗口不重叠（默认组独立）。


# 业务意图：计算峰谷系数发布 checksum，随快照冻结供审计复现。


# 业务意图：计算计费档案 checksum。
def _require_catalog_view(
    user: User,
    enterprise_id: int,
) -> EnterpriseRateCatalogPrincipal:
    """Require the built-in view capability for the resolved enterprise.

    draft/publish 能力在角色映射中已隐含 view，查看接口统一只校验 view。
    """
    # 调用 enterprise_catalog_principal 获取 principal，供后续业务分支继续处理。
    principal = enterprise_catalog_principal(user, enterprise_id)
    # draft/publish 角色隐含 view，但这里仍统一检查显式查看能力。
    if not principal.can_view:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("auth_permission_denied", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return principal


# 业务意图：Require the built-in draft capability for the resolved enterprise.
def _require_catalog_draft(
    user: User,
    enterprise_id: int,
) -> EnterpriseRateCatalogPrincipal:
    """Require the built-in draft capability for the resolved enterprise."""
    # 调用 enterprise_catalog_principal 获取 principal，供后续业务分支继续处理。
    principal = enterprise_catalog_principal(user, enterprise_id)
    # 根据 not principal.can_draft 选择对应业务分支。
    if not principal.can_draft:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("auth_permission_denied", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return principal


# 业务意图：Require the built-in publish capability for the resolved enterprise.
def _require_catalog_publish(
    user: User,
    enterprise_id: int,
) -> EnterpriseRateCatalogPrincipal:
    """Require the built-in publish capability for the resolved enterprise."""
    # 调用 enterprise_catalog_principal 获取 principal，供后续业务分支继续处理。
    principal = enterprise_catalog_principal(user, enterprise_id)
    # 根据 not principal.can_publish 选择对应业务分支。
    if not principal.can_publish:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("auth_permission_denied", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return principal


# 业务意图：将 RatePublicationError / AccountingError 转为 HTTP 异常。
def _rate_error(request: Request, exc: Exception) -> JSONResponse:
    """将 RatePublicationError / AccountingError 转为 HTTP 异常。"""
    # 根据 isinstance(exc, RatePublicationError) 选择对应业务分支。
    if isinstance(exc, (ValuationConfigurationError, PricingRuleAdminError)):
        # 将 error_response、request、exc.code、str 交还调用方，作为 _rate_error 的处理结果
        return error_response(request, exc.code, str(exc), 409)
    # 依据 isinstance、exc、RatePublicationError 区分处理路径，保证 _rate_error 只执行适用分支
    if isinstance(exc, RatePublicationError):
        # 发布错误使用领域码到 HTTP 状态的稳定映射，避免把业务冲突都返回 500。
        status = _RATE_ERROR_STATUS.get(exc.code, 409)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc.code, str(exc), status)
    # 根据 isinstance(exc, AccountingError) 选择对应业务分支。
    if isinstance(exc, AccountingError):
        # accounting contract 错误保留自身状态码，目录 API 只补充已知覆盖项。
        status = _RATE_ERROR_STATUS.get(exc.code, exc.status_code)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc.code, str(exc), status)
    # 根据 isinstance(exc, ApiBoundaryError) 选择对应业务分支。
    if isinstance(exc, ApiBoundaryError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error_response(request, "rate_catalog_operation_failed", str(exc), 400)


# 业务意图：分页查询辅助，返回行与总数。
async def _rows(
    db: AsyncSession,
    model: Any,
    *,
    page: int,
    per_page: int,
    predicates: tuple[Any, ...] = (),
    ordering: tuple[Any, ...] = (),
) -> dict[str, Any]:
    """分页查询辅助，返回行与总数。"""
    # 调用 select_from 获取 count_statement，供后续业务分支继续处理。
    count_statement = select(func.count()).select_from(model)
    # 调用 select 获取 rows_statement，供后续业务分支继续处理。
    rows_statement = select(model)
    # 根据 predicates 选择对应业务分支。
    if predicates:
        # count 和 rows 必须共用 predicates，分页总数才与当前租户/目录一致。
        count_statement = count_statement.where(*predicates)
        # 调用 where 获取 rows_statement，供后续业务分支继续处理。
        rows_statement = rows_statement.where(*predicates)
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(count_statement) or 0)
    # 调用 list 获取 items，供后续业务分支继续处理。
    items = list(
        # 允许目录使用发布优先排序，其他元数据仍按稳定主键分页。
        (
            await db.execute(
                rows_statement.order_by(*(ordering or (model.id,))).offset((page - 1) * per_page).limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "items": [public_model(item) for item in items],
        "page": page,
        "per_page": per_page,
        "total": total,
    }


# 业务意图：Load a catalog only when both enterprise and catalog ID match.
async def _catalog_for_enterprise(
    db: AsyncSession,
    *,
    enterprise_id: int,
    catalog_id: int,
    for_update: bool = False,
) -> QuotaEqRateCatalog | None:
    """Load a catalog only when both enterprise and catalog ID match."""
    # 调用 where 获取 statement，供后续业务分支继续处理。
    statement = select(QuotaEqRateCatalog).where(
        QuotaEqRateCatalog.enterprise_id == enterprise_id,
        QuotaEqRateCatalog.id == catalog_id,
    )
    # 目录对象按企业和 ID 双重限定；写操作可在同一查询上追加行锁。
    if for_update:
        # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
        statement = statement.with_for_update()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (await db.execute(statement)).scalar_one_or_none()


# 业务意图：列出规范模型。
@router.get("/quota-eq-rate-catalogs", response_model=ApiEnvelope[PageData[RateCatalogRead]])
async def list_rate_catalogs(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    列出 QUOTA-EQ 费率目录。

    业务用途：查看已发布/草稿目录版本。
    权限要求：企业价目查看能力（draft/publish 隐含可看）；管理员必须显式选择企业。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 resolve_catalog_enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_view 完成当前阶段的外部交互或状态处理。
        _require_catalog_view(current_user, owner)
        # 目录列表先解析租户并校验 view，再委托通用分页查询。
        return response(
            request,
            await _rows(
                db,
                QuotaEqRateCatalog,
                page=page,
                per_page=per_page,
                predicates=(QuotaEqRateCatalog.enterprise_id == owner,),
                # Keep the active version visible even after many draft/history revisions.
                ordering=(case((QuotaEqRateCatalog.status == "published", 0), else_=1), QuotaEqRateCatalog.id.desc()),
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _rate_error(request, exc)


# 业务意图：创建费率目录版本。


# 业务意图：列出目录内模型费率行。
@router.get(
    "/quota-eq-rate-catalogs/{catalog_id}/rates",
    response_model=ApiEnvelope[PageData[CatalogRateRead]],
)
async def list_catalog_rates(
    catalog_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    collection_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """
    列出目录内模型费率行。

    业务用途：查看各维度 QUOTA-EQ 单价、原币价格与固定折算溯源。
    权限要求：企业价目查看能力（draft/publish 隐含可看）。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 resolve_catalog_enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_view 完成当前阶段的外部交互或状态处理。
        _require_catalog_view(current_user, owner)
        # 调用 _catalog_for_enterprise 获取 catalog，供后续业务分支继续处理。
        catalog = await _catalog_for_enterprise(
            db,
            enterprise_id=owner,
            catalog_id=positive_int(catalog_id, "catalog_id"),
        )
        # 目录所属企业已在 helper 中限定，以下明细查询不会跨租户泄露。
        if catalog is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("quota_eq_catalog_not_found", status_code=404)
        # 调用 int 获取 total，供后续业务分支继续处理。
        total = int(
            await db.scalar(
                select(func.count())
                .select_from(QuotaEqModelRate)
                .where(
                    QuotaEqModelRate.enterprise_id == owner,
                    QuotaEqModelRate.catalog_id == catalog.id,
                    # 可选模型过滤只缩小当前租户目录内的范围，总数与行查询保持一致。
                    (QuotaEqModelRate.collection_id == collection_id) if isinstance(collection_id, int) else true(),
                )
            )
            or 0
        )
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(QuotaEqModelRate)
                    .where(
                        QuotaEqModelRate.enterprise_id == owner,
                        QuotaEqModelRate.catalog_id == catalog.id,
                        # 手工编辑按模型读取，未指定模型时仍仅返回已授权目录中的原价。
                        (QuotaEqModelRate.collection_id == collection_id) if isinstance(collection_id, int) else true(),
                    )
                    .order_by(QuotaEqModelRate.id)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # Include canonical names so the editor never forces users to identify a model by database ID.
        models = (
            (
                await db.execute(
                    select(ModelCollection).where(ModelCollection.id.in_({item.collection_id for item in rows}))
                )
            )
            .scalars()
            .all()
        )
        # 按此处筛选与映射规则准备 codes，限定后续处理的数据范围
        codes = {item.id: item.code for item in models}
        # 将 response、request、page、per_page、total 交还调用方，作为 list_catalog_rates 的处理结果
        return response(
            request,
            {
                "items": [{**public_model(item), "model_code": codes[item.collection_id]} for item in rows],
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _rate_error(request, exc)


# 业务意图：向目录添加模型费率行。


# 业务意图：列出目录内峰谷时间系数。


# 业务意图：向目录添加峰谷时间系数。


# 业务意图：草稿目录的发布预览 checksum，与发布冻结使用同一 digest 函数。


# 业务意图：加载试算模型身份；与准入口径一致要求 active 模型，否则视为映射缺失。


# 业务意图：试算 = 解析 + 估值：复用准入同一解析路径，不写入 usage_record / outbox。


# 业务意图：试算目录估值。


# 业务意图：发布费率目录。


# 业务意图：退役费率目录。


# 业务意图：列出模型别名。
@router.post("/quota-eq-rate-catalogs", response_model=ApiEnvelope[RateCatalogRead])
async def create_rate_catalog(
    request: Request,
    body: RateCatalogCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """复制当前企业价目原价目录为完整新草稿。"""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Tenant authorization precedes all catalog discovery and mutations.
        owner = resolve_catalog_enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_catalog_draft 完成 create_rate_catalog 此阶段的边界操作
        _require_catalog_draft(current_user, owner)
        # 完整复制当前发布目录后提交，并刷新数据库生成字段供同步序列化。
        row = await ModelPriceService(db).draft(owner, body.name)
        # 等待 commit 完成 create_rate_catalog 此阶段的边界操作
        await commit(db, row)
        # 将 response、request、public_model、row 交还调用方，作为 create_rate_catalog 的处理结果
        return response(request, public_model(row), status_code=201)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 草稿复制任一步失败都回滚，统一映射为管理接口错误。
        await db.rollback()
        # 将 _rate_error、request、exc 交还调用方，作为 create_rate_catalog 的处理结果
        return _rate_error(request, exc)


@router.post("/quota-eq-rate-catalogs/import", response_model=ApiEnvelope[PriceImportResult])
async def import_catalog_prices(
    request: Request,
    body: PriceImport,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """预览或原子导入企业价目原价；新增、更新、跳过，未涉及条目保留，原文件不保存。"""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 预览也需要草稿权限，避免未授权用户枚举模型原价差异。
        owner = resolve_catalog_enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_catalog_draft 完成 import_catalog_prices 此阶段的边界操作
        _require_catalog_draft(current_user, owner)
        # 服务层先验证全部条目，再一次合并；这里只接收解析后的结构化 JSON。
        result = await ModelPriceService(db).import_prices(owner, body)
        # 依据 body.preview 区分处理路径，保证 import_catalog_prices 只执行适用分支
        if body.preview:
            # Preview cannot leave any lock or accidental pending write in the request session.
            await db.rollback()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 应用阶段一次提交全部差异，任一失败都不能留下部分新价格。
            await db.commit()
        # 将 response、request、result 交还调用方，作为 import_catalog_prices 的处理结果
        return response(request, result)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 包括提交失败在内都撤销本次导入，让客户端可以安全修正后重试。
        await db.rollback()
        # 将 _rate_error、request、exc 交还调用方，作为 import_catalog_prices 的处理结果
        return _rate_error(request, exc)


@router.post("/quota-eq-rate-catalogs/{catalog_id}/publish", response_model=ApiEnvelope[RateCatalogRead])
async def publish_rate_catalog(
    catalog_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """发布企业价目原价新版本；仅新准入请求采用，在途快照不变。"""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 发布权限高于草稿权限，企业归属先于目录查询和任何状态切换校验。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_publish 完成 publish_rate_catalog 此阶段的边界操作
        _require_catalog_publish(current_user, owner)
        # 服务层持有发布锁完成新旧切换；提交前不对外宣称新版本已生效。
        row = await ModelPriceService(db).publish(owner, catalog_id, current_user.id)
        # 等待 commit 完成 publish_rate_catalog 此阶段的边界操作
        await commit(db, row)
        # 将 response、request、public_model、row 交还调用方，作为 publish_rate_catalog 的处理结果
        return response(request, public_model(row))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 校验或提交失败时旧目录保持原状态，草稿可修正后重新发布。
        await db.rollback()
        # 将 _rate_error、request、exc 交还调用方，作为 publish_rate_catalog 的处理结果
        return _rate_error(request, exc)


@router.post("/quota-eq-rate-catalogs/{catalog_id}/retire", response_model=ApiEnvelope[RateCatalogRead])
async def retire_rate_catalog(
    catalog_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """停用企业价目原价目录的新请求选择；已持久化请求仍按准入快照结算。"""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 退役同样要求发布权限，且不能跨企业定位目录。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_publish 完成 retire_rate_catalog 此阶段的边界操作
        _require_catalog_publish(current_user, owner)
        # 先拿全局策略/企业发布锁，再锁目录行，保持与准入一致的锁顺序。
        at = await lock_pricing_configuration(db, owner, publish=True)
        # 异步调用完成后保留 row，供 retire_rate_catalog 后续步骤使用
        row = await ModelPriceService(db).catalog(owner, catalog_id)
        # 草稿或已退役版本不能重复关闭生效窗口。
        if row.status != "published":
            # 终止 retire_rate_catalog 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("quota_eq_catalog_not_published", status_code=409)
        # 仅停止后续准入选择；历史请求已持有原价快照，无需改写其账务。
        row.status, row.effective_to = "retired", at.replace(tzinfo=None)
        # 等待 commit 完成 retire_rate_catalog 此阶段的边界操作
        await commit(db, row)
        # 将 response、request、public_model、row 交还调用方，作为 retire_rate_catalog 的处理结果
        return response(request, public_model(row))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 退役失败不能残留半更新的目录状态或有效期。
        await db.rollback()
        # 将 _rate_error、request、exc 交还调用方，作为 retire_rate_catalog 的处理结果
        return _rate_error(request, exc)


# Discovery shares catalog draft authorization; only public snapshots are cross-tenant.


@router.get("/quota-eq-rate-catalogs/models-dev/providers")
async def models_dev_providers(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    refresh: bool = False,
    current_user: User = Depends(get_current_user),
):
    """Fetch provider identities only; never send the complete external catalog to browsers."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_catalog_enterprise_id 取得 owner，供 models_dev_providers 后续步骤使用
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_draft 完成 models_dev_providers 此阶段的边界操作
        _require_catalog_draft(current_user, owner)
        # 异步调用完成后保留 snapshot，供 models_dev_providers 后续步骤使用
        snapshot = await models_dev_cache.get(refresh=refresh)
        # 将 response、request、snapshot.id、snapshot.fetched_at、key 交还调用方，作为 models_dev_providers 的处理结果
        return response(
            request,
            {
                "snapshot_id": snapshot.id,
                "fetched_at": snapshot.fetched_at,
                "items": [
                    {"id": key, "name": str(value.get("name", key))} for key, value in sorted(snapshot.data.items())
                ],
            },
        )
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 将 _rate_error、request、exc 交还调用方，作为 models_dev_providers 的处理结果
        return _rate_error(request, exc)


@router.get("/quota-eq-rate-catalogs/models-dev/models")
async def models_dev_models(
    request: Request,
    provider_id: str = Query(..., min_length=1, max_length=256),
    enterprise_id: int | None = Query(None, gt=0),
    q: str = Query("", max_length=256),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    tier: str | None = Query(None, pattern="^(default|priority)$"),
    price_status: str | None = Query(None, pattern="^(ready|blocked)$"),
    snapshot_id: str | None = Query(None),
    current_user: User = Depends(get_current_user),
):
    """Search and paginate only within the explicitly selected source provider."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_catalog_enterprise_id 取得 owner，供 models_dev_models 后续步骤使用
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_draft 完成 models_dev_models 此阶段的边界操作
        _require_catalog_draft(current_user, owner)
        # 异步调用完成后保留 snapshot，供 models_dev_models 后续步骤使用
        snapshot = await models_dev_cache.get(snapshot_id=snapshot_id)
        # 将 response、request、page_models、snapshot、provider_id 交还调用方，作为 models_dev_models 的处理结果
        return response(
            request,
            page_models(
                snapshot, provider_id, q=q, page=page, page_size=page_size, tier=tier, price_status=price_status
            ),
        )
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 将 _rate_error、request、exc 交还调用方，作为 models_dev_models 的处理结果
        return _rate_error(request, exc)


@router.post("/quota-eq-rate-catalogs/models-dev/import")
async def models_dev_import(
    request: Request,
    body: ModelsDevImport,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Preview or apply selected external prices to a draft, with atomic replay receipts."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_catalog_enterprise_id 取得 owner，供 models_dev_import 后续步骤使用
        owner = resolve_catalog_enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_catalog_draft 完成 models_dev_import 此阶段的边界操作
        _require_catalog_draft(current_user, owner)
        # 异步调用完成后保留 result，供 models_dev_import 后续步骤使用
        result = await ModelsDevImportService(db).run(owner, current_user.id, body)
        # 依据 body.preview 区分处理路径，保证 models_dev_import 只执行适用分支
        if body.preview:
            # 回滚事务，撤销尚未提交的数据库变更
            await db.rollback()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 提交事务，使本次数据库变更生效
            await db.commit()
        # 将 response、request、result 交还调用方，作为 models_dev_import 的处理结果
        return response(request, result)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 将 _rate_error、request、exc 交还调用方，作为 models_dev_import 的处理结果
        return _rate_error(request, exc)


# 定义异步函数 list_model_collections，接收 request, enterprise_id, page, per_page, db, current_us…
@router.get("/model-collections")
async def list_model_collections(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_catalog_enterprise_id 取得 owner，供 list_model_collections 后续步骤使用
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_view 完成 list_model_collections 此阶段的边界操作
        _require_catalog_view(current_user, owner)
        # 异步调用完成后保留 data，供 list_model_collections 后续步骤使用
        data = await _rows(
            db, ModelCollection, page=page, per_page=per_page, predicates=(ModelCollection.enterprise_id == owner,)
        )
        # 按此处筛选与映射规则准备 ids，限定后续处理的数据范围
        ids = [item["id"] for item in data["items"]]
        # 保存 aliases 的阶段状态，供 list_model_collections 后续判断与输出复用
        aliases = (
            (
                await db.scalars(
                    select(CollectionAlias).where(
                        CollectionAlias.enterprise_id == owner,
                        CollectionAlias.collection_id.in_(ids),
                        CollectionAlias.status == "active",
                    )
                )
            ).all()
            if ids
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else []
        )
        # 为 list_model_collections 固定 grouped 的成员与顺序，后续处理以此集合为边界
        grouped: dict[int, list[str]] = {}
        # 逐轮处理 aliases，使 list_model_collections 按声明的范围推进
        for alias in aliases:
            # 通过 grouped.setdefault(…).append 维护 list_model_collections 的阶段集合，使后续成员处理基于最新状态
            grouped.setdefault(alias.collection_id, []).append(alias.alias)
        # 逐轮处理 data，使 list_model_collections 按声明的范围推进
        for item in data["items"]:
            # 经 grouped.get 取得 item['aliases']，供 list_model_collections 后续步骤使用
            item["aliases"] = grouped.get(item["id"], [])
        # 将 response、request、data 交还调用方，作为 list_model_collections 的处理结果
        return response(request, data)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ApiBoundaryError, AccountingError) as exc:
        # 将 _rate_error、request、exc 交还调用方，作为 list_model_collections 的处理结果
        return _rate_error(request, exc)


# 定义异步函数 preview_collection_sources，接收 request, body, db, current_user
@router.post("/model-collections/source-preview")
async def preview_collection_sources(
    request: Request,
    body: CollectionSourcePreview,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_catalog_enterprise_id 取得 owner，供 preview_collection_sources 后续步骤使用
        owner = resolve_catalog_enterprise_id(current_user, body.enterprise_id)
        # 调用 _require_catalog_view 完成 preview_collection_sources 此阶段的边界操作
        _require_catalog_view(current_user, owner)
        # 将 response、request、CollectionService(…).preview_sources… 交还调用方，作为 preview_collection_sources 的处理结果
        return response(request, await CollectionService(db).preview_sources(owner, body.source_rules))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ApiBoundaryError, AccountingError) as exc:
        # 将 _rate_error、request、exc 交还调用方，作为 preview_collection_sources 的处理结果
        return _rate_error(request, exc)


# 定义异步函数 read_model_collection，接收 collection_id, request, enterprise_id, db, current_user
@router.get("/model-collections/{collection_id}")
async def read_model_collection(
    collection_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_catalog_enterprise_id 取得 owner，供 read_model_collection 后续步骤使用
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_catalog_view 完成 read_model_collection 此阶段的边界操作
        _require_catalog_view(current_user, owner)
        # 经 CollectionService 取得 service，供 read_model_collection 后续步骤使用
        service = CollectionService(db)
        # 将 response、request、service.detail、service.get、owner 交还调用方，作为 read_model_collection 的处理结果
        return response(request, await service.detail(await service.get(owner, collection_id)))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ApiBoundaryError, AccountingError) as exc:
        # 将 _rate_error、request、exc 交还调用方，作为 read_model_collection 的处理结果
        return _rate_error(request, exc)


# 定义异步函数 _save_collection，接收 request, db, user, body, collection_id
async def _save_collection(request, db, user, body, collection_id=None):
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 resolve_catalog_enterprise_id 取得 owner，供 _save_collection 后续步骤使用
        owner = resolve_catalog_enterprise_id(user, body.enterprise_id)
        # 调用 _require_catalog_draft 完成 _save_collection 此阶段的边界操作
        _require_catalog_draft(user, owner)
        # 依据 body.enable 区分处理路径，保证 _save_collection 只执行适用分支
        if body.enable:
            # 调用 _require_catalog_publish 完成 _save_collection 此阶段的边界操作
            _require_catalog_publish(user, owner)
        # 经 CollectionService 取得 service，供 _save_collection 后续步骤使用
        service = CollectionService(db)
        # 异步调用完成后保留 row，供 _save_collection 后续步骤使用
        row = await service.save(owner, user.id, body, collection_id)
        # 保存 result 的阶段状态，供 _save_collection 后续判断与输出复用
        result = service.result or await service.detail(row)
        # 等待 commit 完成 _save_collection 此阶段的边界操作
        await commit(db)
        # 将 response、request、result 交还调用方，作为 _save_collection 的处理结果
        return response(request, result)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ApiBoundaryError, AccountingError, ValuationConfigurationError, PricingRuleAdminError, ValueError) as exc:
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 将 _rate_error、request、exc 交还调用方，作为 _save_collection 的处理结果
        return _rate_error(request, exc)


# 定义异步函数 create_model_collection，接收 request, body, db, current_user
@router.post("/model-collections")
async def create_model_collection(
    request: Request,
    body: CollectionWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 将 _save_collection、request、db、current_user、body 交还调用方，作为 create_model_collection 的处理结果
    return await _save_collection(request, db, current_user, body)


# 定义异步函数 update_model_collection，接收 collection_id, request, body, db, current_user
@router.put("/model-collections/{collection_id}")
async def update_model_collection(
    collection_id: int,
    request: Request,
    body: CollectionWrite,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 将 _save_collection、request、db、current_user、body 交还调用方，作为 update_model_collection 的处理结果
    return await _save_collection(request, db, current_user, body, collection_id)
