"""Retained enterprise management endpoints with explicit tenant scope."""

# 模块说明：实现 enterprises 的职责、边界和可观察行为。

# 时区选项来自服务端同一份 IANA 数据，创建校验与下拉选项保持一致。
from zoneinfo import available_timezones

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# Enterprise creation is the authoritative business-calendar configuration point.
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import (
    ApiBoundaryError,
    commit,
    enterprise_scope,
    error_response,
    public_model,
    response,
    text_value,
)

# 复用共享边界 app.domains.business_time，避免在本模块复制其规则
from app.domains.business_time import business_timezone, validate_business_timezone

# 复用共享边界 app.domains.governance.account_initialization，避免在本模块复制其规则
from app.domains.governance.account_initialization import (
    QuotaAccountInitializationService,
)

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError

# 复用共享边界 app.domains.governance.operation_reason_service，避免在本模块复制其规则
from app.domains.governance.operation_reason_service import OperationReasonService

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.supply.enterprise_initialization，避免在本模块复制其规则
from app.domains.supply.enterprise_initialization import ensure_enterprise_providers

# 复用共享边界 app.utils.business_calendar，避免在本模块复制其规则
from app.utils.business_calendar import business_period

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Enterprise Management"])


# 静态路径先于企业 ID 路径注册；时区目录不含企业数据。
@router.get("/enterprises/timezones")
async def list_enterprise_timezones(request: Request, current_user: User = Depends(get_current_user)) -> JSONResponse:
    """返回后端可校验的业务时区和部署默认值。"""
    # 使用实际配置默认值，禁止根据操作者浏览器位置改变企业账期。
    return response(request, {"items": sorted(available_timezones()), "default": settings.BUSINESS_TIMEZONE})


# 业务意图：按当前用户可见范围分页查询企业，并支持编码/名称关键词过滤。
@router.get("/enterprises")
async def list_enterprises(
    request: Request,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    keyword: str = "",
    selectable: bool = False,
) -> JSONResponse:
    """按当前用户可见范围分页查询企业，并支持编码/名称关键词过滤。"""
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions = [] if current_user.role == "admin" else [Enterprise.id == current_user.enterprise_id]
    # 只在业务下拉隐藏稳定的初始化占位企业，组织管理与历史数据仍可访问。
    if selectable and current_user.role == "admin":
        # 通过 conditions.append 维护 list_enterprises 的阶段集合，使后续成员处理基于最新状态
        conditions.append(~((Enterprise.id == 1) & (Enterprise.code == "default")))
    # 根据 keyword.strip() 选择对应业务分支。
    if keyword.strip():
        # 准备 pattern，作为当前流程的中间状态或输出数据。
        pattern = f"%{keyword.strip()}%"
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(or_(Enterprise.code.ilike(pattern), Enterprise.name.ilike(pattern)))
    # 调用 int 获取 total，供后续业务分支继续处理。
    total = int(await db.scalar(select(func.count()).select_from(Enterprise).where(*conditions)) or 0)
    # 调用 list 获取 rows，供后续业务分支继续处理。
    rows = list(
        (
            await db.execute(
                select(Enterprise)
                .where(*conditions)
                .order_by(Enterprise.id)
                .offset((page - 1) * per_page)
                .limit(per_page)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(
        request,
        {"items": [public_model(row) for row in rows], "page": page, "per_page": per_page, "total": total},
    )


# 业务意图：创建企业、初始化根额度账户和操作原因，并写入审计事件。
@router.post("/enterprises")
async def create_enterprise(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建企业、初始化根额度账户和操作原因，并写入审计事件。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 current_user.role != 'admin' 选择对应业务分支。
        if current_user.role != "admin":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("enterprise_create_forbidden", status_code=403)
        # 调用 Enterprise 获取 enterprise，供后续业务分支继续处理。
        enterprise = Enterprise(
            name=text_value(body.get("name"), "name", maximum=128),
            code=text_value(body.get("code"), "code", maximum=64),
            contact_name=body.get("contact_name"),
            contact_email=body.get("contact_email"),
            contact_phone=body.get("contact_phone"),
            config=body.get("config") or {},
            base_currency=str(body.get("base_currency") or "CNY").upper(),
            # Capture a validated business timezone; never infer it from the browser.
            financial_timezone=validate_business_timezone(body.get("financial_timezone") or settings.BUSINESS_TIMEZONE),
            cost_rounding_scale=int(body.get("cost_rounding_scale", 6)),
            cost_rounding_mode=str(body.get("cost_rounding_mode") or "ROUND_HALF_UP"),
            is_active=bool(body.get("is_active", True)),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(enterprise)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 ensure_enterprise_providers 获取 builtin_providers_created，供后续业务分支继续处理。
        builtin_providers_created = await ensure_enterprise_providers(db, enterprise.id)
        # 调用 SqlAlchemyGovernanceRepository 获取 repository，供后续业务分支继续处理。
        repository = SqlAlchemyGovernanceRepository(db)
        # 调用 ensure_enterprise_root 完成当前阶段的外部交互或状态处理。
        await QuotaAccountInitializationService(repository).ensure_enterprise_root(
            enterprise.id,
            enterprise_name=enterprise.name,
        )
        # 调用 ensure_enterprise_defaults 获取 operation_reason_defaults_created，供后续业务分支继续处理。
        operation_reason_defaults_created = await OperationReasonService(repository).ensure_enterprise_defaults(
            enterprise.id,
            actor_user_id=current_user.id,
        )
        # 调用 log 完成当前阶段的外部交互或状态处理。
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=enterprise.id,
            action="enterprise.create",
            target_type="enterprise",
            target_id=enterprise.id,
            detail={
                "name": enterprise.name,
                "code": enterprise.code,
                "operation_reason_defaults_created": operation_reason_defaults_created,
                "builtin_providers_created": builtin_providers_created,
            },
            is_privileged=True,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, enterprise)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(enterprise), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (ApiBoundaryError, GovernanceError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 根据 isinstance(exc, GovernanceError) 选择对应业务分支。
        if isinstance(exc, GovernanceError):
            # 调用 ApiBoundaryError 获取 exc，供后续业务分支继续处理。
            exc = ApiBoundaryError(exc.code, exc.message, status_code=exc.status_code)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：仅系统管理员可操作；目标企业不存在时返回 404。
async def _require_enterprise(
    db: AsyncSession,
    current_user: User,
    enterprise_id: int,
) -> Enterprise:
    """仅系统管理员可操作；目标企业不存在时返回 404。"""
    # 根据 current_user.role != 'admin' 选择对应业务分支。
    if current_user.role != "admin":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("enterprise_create_forbidden", status_code=403)
    # 调用 get 获取 enterprise，供后续业务分支继续处理。
    enterprise = await db.get(Enterprise, enterprise_id)
    # 根据 enterprise is None 选择对应业务分支。
    if enterprise is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("enterprise_not_found", status_code=404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return enterprise


# 业务意图：更新系统管理员指定的企业基础信息并记录变更审计。
@router.put("/enterprises/{enterprise_id}")
async def update_enterprise(
    request: Request,
    enterprise_id: int,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """更新系统管理员指定的企业基础信息并记录变更审计。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_enterprise 获取 enterprise，供后续业务分支继续处理。
        enterprise = await _require_enterprise(db, current_user, enterprise_id)
        # 调用 text_value 获取 name，供后续业务分支继续处理。
        name = text_value(body.get("name"), "name", maximum=128)
        # Existing calendars are immutable through ordinary edits to protect historical boundaries.
        if "financial_timezone" in body and body["financial_timezone"] != enterprise.financial_timezone:
            # 终止 update_enterprise 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("business_timezone_locked", status_code=409)
        # 调用 text_value 获取 code，供后续业务分支继续处理。
        code = text_value(body.get("code"), "code", maximum=64)
        # 根据 code != enterprise.code 选择对应业务分支。
        if code != enterprise.code:
            # 调用 scalar_one_or_none 获取 occupied，供后续业务分支继续处理。
            occupied = (
                await db.execute(select(Enterprise.id).where(Enterprise.code == code, Enterprise.id != enterprise.id))
            ).scalar_one_or_none()
            # 根据 occupied is not None 选择对应业务分支。
            if occupied is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError("enterprise_code_exists", status_code=400)
        # 准备 enterprise.name，作为当前流程的中间状态或输出数据。
        enterprise.name = name
        # 准备 enterprise.code，作为当前流程的中间状态或输出数据。
        enterprise.code = code
        # 调用 get 获取 enterprise.contact_name，供后续业务分支继续处理。
        enterprise.contact_name = body.get("contact_name")
        # 调用 get 获取 enterprise.contact_email，供后续业务分支继续处理。
        enterprise.contact_email = body.get("contact_email")
        # 调用 log 完成当前阶段的外部交互或状态处理。
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=current_user.enterprise_id,
            action="enterprise.update",
            target_type="enterprise",
            target_id=enterprise.id,
            detail={
                "name": name,
                "code": code,
                "contact_name": enterprise.contact_name,
                "contact_email": enterprise.contact_email,
            },
            comment=text_value(body.get("comment"), "comment", required=False, maximum=512),
            is_privileged=True,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, enterprise)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(enterprise))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 业务意图：按请求切换企业启用状态；重复设置目标状态时保持幂等返回。
@router.put("/enterprises/{enterprise_id}/toggle")
async def toggle_enterprise(
    request: Request,
    enterprise_id: int,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """按请求切换企业启用状态；重复设置目标状态时保持幂等返回。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _require_enterprise 获取 enterprise，供后续业务分支继续处理。
        enterprise = await _require_enterprise(db, current_user, enterprise_id)
        # 根据 not isinstance(body.get('is_active'), bool) 选择对应业务分支。
        if not isinstance(body.get("is_active"), bool):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("invalid_request", status_code=400)
        # 准备 target_active，作为当前流程的中间状态或输出数据。
        target_active = body["is_active"]
        # 根据 enterprise.is_active == target_active 选择对应业务分支。
        if enterprise.is_active == target_active:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return response(request, public_model(enterprise))
        # 准备 enterprise.is_active，作为当前流程的中间状态或输出数据。
        enterprise.is_active = target_active
        # 调用 log 完成当前阶段的外部交互或状态处理。
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=current_user.enterprise_id,
            action="enterprise.enable" if target_active else "enterprise.disable",
            target_type="enterprise",
            target_id=enterprise.id,
            detail={"is_active": target_active},
            comment=text_value(body.get("comment"), "comment", required=False, maximum=512),
            is_privileged=True,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, enterprise)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(enterprise))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ApiBoundaryError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]


# A dedicated read endpoint supplies the same calendar to every browser and UI role.
@router.get("/business-time")
async def read_business_time(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return the authorized business timezone and current natural UTC periods."""
    # Scope resolution precedes any enterprise lookup to prevent cross-tenant disclosure.
    try:
        # 经 enterprise_scope 取得 owner，供 read_business_time 后续步骤使用
        owner = enterprise_scope(current_user, enterprise_id, required=False)
        # 异步调用完成后保留 zone，供 read_business_time 后续步骤使用
        zone = await business_timezone(db, owner)
        # 经 utc_now 取得 now，供 read_business_time 后续步骤使用
        now = utc_now()
        # 为 read_business_time 固定 periods 的成员与顺序，后续处理以此集合为边界
        periods = {}
        # 逐轮处理 此处限定的输入，使 read_business_time 按声明的范围推进
        for period in ("today", "week", "month"):
            # 经 business_period 取得 (start, end)，供 read_business_time 后续步骤使用
            start, end = business_period(now, zone, period)
            # 为 read_business_time 固定 periods[period] 的成员与顺序，后续处理以此集合为边界
            periods[period] = {"start_at": start, "end_at": end}
        # 将 response、request、owner、zone、now 交还调用方，作为 read_business_time 的处理结果
        return response(request, {"enterprise_id": owner, "timezone": zone, "now": now, "periods": periods})
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ApiBoundaryError as exc:
        # 将 error_response、request、exc 交还调用方，作为 read_business_time 的处理结果
        return error_response(request, exc)
