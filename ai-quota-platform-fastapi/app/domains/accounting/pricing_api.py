"""HTTP administration and simulation APIs for provider-native pricing rules."""

# 模块说明：实现 pricing_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 suppress 依赖，使 pricing_api 使用标准接口完成其职责
from contextlib import suppress

# 装配 Decimal 依赖，使 pricing_api 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 pricing_api 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 服务端筛选和已发布优先排序，保证大规模版本历史不会遮住当前配置。
from sqlalchemy import case, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    ActualBillingEvidence,
    BillableUsageSnapshot,
    GovernancePricingError,
    GovernancePricingMode,
)

# 所有普通按量读写入口复用相同锁顺序，避免试算、发布和准入相互倒置。
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用共享边界 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import (
    QuotaEqPricingRuleVersion,
)

# Joint publication reuses existing version DTOs and a single transaction coordinator.
from app.domains.accounting.pricing_publication import (
    PricingPublicationService,
    PublicationApply,
    PublicationPreview,
    PublicationResult,
    PublicationSelection,
)

# 复用共享边界 app.domains.accounting.pricing_schemas，避免在本模块复制其规则
from app.domains.accounting.pricing_schemas import (
    ApiEnvelope,
    PageData,
    PricingRuleCreate,
    PricingRuleDetailRead,
    PricingRuleRead,
    PricingSimulationCreate,
    PricingSimulationRead,
)

# 复用共享边界 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import (
    GovernancePricingAdminService,
    PricingRuleAdminError,
)

# 复用共享边界 app.domains.accounting.rate_api，避免在本模块复制其规则
from app.domains.accounting.rate_api import (
    _require_catalog_publish,
    enterprise_catalog_principal,
    resolve_catalog_enterprise_id,
)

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

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/quota-eq-pricing-rules", tags=["QUOTA-EQ Pricing"])

# 准备 _ERROR_STATUS，作为当前流程的中间状态或输出数据。
_ERROR_STATUS = {
    "pricing_rule_not_found": 404,
    "pricing_rule_not_draft": 409,
    "pricing_rule_not_published": 409,
    "pricing_rule_account_scope_mismatch": 409,
    "pricing_rule_dimensions_incomplete": 409,
    "pricing_rule_effective_interval_overlap": 409,
    "pricing_rule_rates_missing": 409,
    "pricing_rule_request_rates_forbidden": 409,
    "pricing_rule_dimensions_missing": 409,
    "pricing_rule_model_rates_missing": 409,
    "pricing_rule_modifier_checksum_mismatch": 409,
    "pricing_rule_retired": 409,
    "pricing_rule_scope_shape_invalid": 400,
    "pricing_rule_provider_scope_mismatch": 409,
    "pricing_rule_subscription_fields_forbidden": 400,
}


# 业务意图：Apply the existing enterprise catalog capability map to pricing rules.
def _require_capability(user: User, enterprise_id: int, capability: str) -> None:
    """Apply the existing enterprise catalog capability map to pricing rules."""
    # 复用企业目录的主体能力矩阵，保证查看、起草、发布三类权限口径一致。
    principal = enterprise_catalog_principal(user, enterprise_id)
    # 准备 allowed，作为当前流程的中间状态或输出数据。
    allowed = {
        "view": principal.can_view,
        "draft": principal.can_draft,
        "publish": principal.can_publish,
    }[capability]
    # 权限拒绝在 API 边界统一表现为稳定的 403 错误，不泄露规则是否存在。
    if not allowed:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("auth_permission_denied", status_code=403)


# 业务意图：Map stable domain errors at the HTTP boundary.
def _pricing_error(request: Request, exc: Exception) -> JSONResponse:
    """Map stable domain errors at the HTTP boundary."""
    # 管理服务错误优先按稳定错误码映射，避免把领域异常直接暴露给客户端。
    if isinstance(exc, PricingRuleAdminError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(
            request,
            exc.code,
            exc.code.replace("_", " "),
            _ERROR_STATUS.get(exc.code, 400),
        )
    # 估值域也使用同一套公开错误码，因此客户端无需区分异常来源。
    if isinstance(exc, GovernancePricingError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(
            request,
            exc.code,
            exc.code.replace("_", " "),
            _ERROR_STATUS.get(exc.code, 400),
        )
    # 已被 API 边界标准化的异常直接复用其状态码和消息。
    if isinstance(exc, ApiBoundaryError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)
    # 未分类异常只保留可读消息，统一归入规则操作失败。
    return error_response(request, "pricing_rule_operation_failed", str(exc), 400)


# 业务意图：处理 方法 _rule_public 对应的领域操作、校验或转换。
def _rule_public(row: QuotaEqPricingRuleVersion) -> dict[str, Any]:
    # 规则公共视图隐藏供应商账号和订阅版本等内部关联键。
    """处理 方法 _rule_public 对应的领域操作、校验或转换。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return public_model(
        row,
        hidden={"provider_account_key", "subscription_product_version_key"},
    )


# 业务意图：处理 方法 _modifier_public 对应的领域操作、校验或转换。


# 业务意图：整理 方法 _detail 对应的展示或接口载荷，保持现有字段语义。
async def _detail(
    service: GovernancePricingAdminService,
    row: QuotaEqPricingRuleVersion,
) -> dict[str, Any]:
    # 日历已内嵌在规则头，模型原价由独立企业目录维护。
    """整理 方法 _detail 对应的展示或接口载荷，保持现有字段语义。"""
    # 返回统一规则投影，不再拼接已移除的供应商单价和标量峰谷子表。
    return {"rule": _rule_public(row)}


# 业务意图：List provider-native governance rule versions for one enterprise.
@router.get("", response_model=ApiEnvelope[PageData[PricingRuleRead]])
async def list_pricing_rules(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    provider_account_id: int | None = Query(None, gt=0),
    scope_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """List provider-native governance rule versions for one enterprise."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 先解析调用方可访问的企业，再执行只读能力检查，避免越权分页查询。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_capability 完成当前阶段的外部交互或状态处理。
        _require_capability(current_user, owner, "view")
        # 准备 predicate，作为当前流程的中间状态或输出数据。
        predicate = QuotaEqPricingRuleVersion.enterprise_id == owner
        # 总数和当前页分开计算，保证分页元数据与返回行数的语义稳定。
        if isinstance(provider_id, int):
            # Filter on the server so large enterprise histories cannot hide the selected supplier.
            predicate = predicate & (QuotaEqPricingRuleVersion.provider_id == provider_id)
        # 账号合同与供应商默认规则独立筛选，分页不能混入另一作用域的历史。
        if isinstance(scope_type, str):
            # 保存 predicate 的阶段状态，供 list_pricing_rules 后续判断与输出复用
            predicate = predicate & (QuotaEqPricingRuleVersion.scope_type == scope_type)
        # 账号过滤仍附加在企业条件上，不能借账号 ID 跨租户读取规则。
        if isinstance(provider_account_id, int):
            # 保存 predicate 的阶段状态，供 list_pricing_rules 后续判断与输出复用
            predicate = predicate & (QuotaEqPricingRuleVersion.provider_account_id == provider_account_id)
        # 总数与行查询采用同一筛选条件，分页器不暴露其他作用域记录数。
        total = int(await db.scalar(select(func.count()).select_from(QuotaEqPricingRuleVersion).where(predicate)) or 0)
        # 已发布版本优先，其余版本倒序，避免大量草稿把有效规则挤出首屏。
        rows = list(
            (
                await db.execute(
                    select(QuotaEqPricingRuleVersion)
                    .where(predicate)
                    .order_by(
                        case((QuotaEqPricingRuleVersion.status == "published", 0), else_=1),
                        QuotaEqPricingRuleVersion.id.desc(),
                    )
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 公共投影统一过滤内部字段，避免列表接口泄露持久化关联信息。
        return response(
            request,
            {
                "items": [_rule_public(item) for item in rows],
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 列表查询也必须经过同一边界映射，保持错误响应格式一致。
        return _pricing_error(request, exc)


# 业务意图：Read one complete rule aggregate including price and time-window evidence.
@router.get("/{rule_id}", response_model=ApiEnvelope[PricingRuleDetailRead])
async def read_pricing_rule(
    rule_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Read one complete rule aggregate including price and time-window evidence."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 详情读取沿用企业解析和查看权限校验，再加载完整聚合。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_capability 完成当前阶段的外部交互或状态处理。
        _require_capability(current_user, owner, "view")
        # 调用 GovernancePricingAdminService 获取 service，供后续业务分支继续处理。
        service = GovernancePricingAdminService(db)
        # 调用 rule_for_enterprise 获取 row，供后续业务分支继续处理。
        row = await service.rule_for_enterprise(positive_int(rule_id, "rule_id"), enterprise_id=owner)
        # 聚合详情同时返回费率和时间修饰器，避免客户端再拼接内部关系。
        return response(request, await _detail(service, row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 详情读取的领域错误仍由统一映射转换为公开 HTTP 响应。
        return _pricing_error(request, exc)


# 业务意图：Create a new draft version; published versions are never edited in place.
@router.post("", response_model=ApiEnvelope[PricingRuleRead])
async def create_pricing_rule(
    request: Request,
    body: PricingRuleCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Create a new draft version; published versions are never edited in place."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 先把请求模型转换为可供领域服务和 ORM 共同使用的 Python payload。
        payload = body.model_dump(mode="python")
        # 调用 resolve_catalog_enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = resolve_catalog_enterprise_id(current_user, payload.pop("enterprise_id", None))
        # 调用 _require_capability 完成当前阶段的外部交互或状态处理。
        _require_capability(current_user, owner, "draft")
        # 异步调用完成后保留 row，供 create_pricing_rule 后续步骤使用
        row = await GovernancePricingAdminService(db).create_draft(
            enterprise_id=owner,
            payload=payload,
            user_id=positive_int(current_user.id, "user_id"),
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, _rule_public(row), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 创建失败统一回滚为稳定的管理或边界错误响应。
        await db.rollback()
        # 将 _pricing_error、request、exc 交还调用方，作为 create_pricing_rule 的处理结果
        return _pricing_error(request, exc)


# 业务意图：Simulate frozen B/M/R/Q while displaying actual billing only as cost evidence.
@router.post("/{rule_id}/simulate", response_model=ApiEnvelope[PricingSimulationRead])
async def simulate_pricing_rule(
    rule_id: int,
    request: Request,
    body: PricingSimulationCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Simulate frozen B/M/R/Q while displaying actual billing only as cost evidence."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 模拟请求先解析企业并执行查看权限校验，不能借模拟接口跨企业探测规则。
        payload = body.model_dump(mode="python")
        # 调用 resolve_catalog_enterprise_id 获取 owner，供后续业务分支继续处理。
        owner = resolve_catalog_enterprise_id(current_user, payload.pop("enterprise_id", None))
        # 调用 _require_capability 完成当前阶段的外部交互或状态处理。
        _require_capability(current_user, owner, "view")
        # Simulations take the same policy-before-catalog lock order as admission and publication.
        await lock_pricing_configuration(db, owner)
        # 调用 GovernancePricingAdminService 获取 service，供后续业务分支继续处理。
        service = GovernancePricingAdminService(db)
        # 调用 rule_for_enterprise 获取 row，供后续业务分支继续处理。
        row = await service.rule_for_enterprise(rule_id, enterprise_id=owner)
        # 退休版本只保留历史证据，不再接受新的估值模拟。
        if row.status == "retired":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_retired")
        # 调用 snapshot 获取 snapshot，供后续业务分支继续处理。
        snapshot = await service.snapshot(row)
        # 统一按量公式根据模型用量、原价、倍率和中央换算率计算 QUOTA-EQ。
        if snapshot.pricing_mode is GovernancePricingMode.PAYG:

            # 试算只构造独立值对象，不修改账号或供应商的已发布规则。
            from dataclasses import replace

            # 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
            from app.domains.accounting.model_prices import ModelPriceService

            # Preview uses exactly the same catalog binding and account calendar inheritance as admission.
            if snapshot.provider_account_id is not None:
                # 按查询约定提取 supplier，让后续逻辑区分空结果和实际记录
                supplier = (
                    (
                        await db.execute(
                            select(QuotaEqPricingRuleVersion).where(
                                QuotaEqPricingRuleVersion.enterprise_id == owner,
                                QuotaEqPricingRuleVersion.provider_id == snapshot.provider_id,
                                QuotaEqPricingRuleVersion.scope_type == "provider_default",
                                QuotaEqPricingRuleVersion.pricing_mode == "payg",
                                QuotaEqPricingRuleVersion.status == "published",
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                # 账号仅覆盖倍率，必须存在唯一供应商日历才可给出可信试算。
                if len(supplier) != 1:
                    # 终止 simulate_pricing_rule 此条失败路径，将异常交给调用方决定后续处理
                    raise PricingRuleAdminError("payg_supplier_rule_required")
                # 同时记录继承日历的版本身份，使试算结果可解释并与准入契约一致。
                snapshot = replace(
                    snapshot,
                    payg_schedule=dict(supplier[0].payg_schedule or {}),
                    tier_pricing=dict(supplier[0].tier_pricing or {}),
                    supplier_rule_snapshot={
                        "id": supplier[0].id,
                        "checksum": supplier[0].checksum,
                        "version_no": supplier[0].version_no,
                    },
                )
            # 原价和折算由目录服务绑定，允许指定草稿试算但不会发布任何配置。
            snapshot = await ModelPriceService(db).bind(
                snapshot,
                payload["collection_id"],
                payload["service_tier"],
                payload.get("occurred_at") or utc_now(),
                catalog_id=payload.get("catalog_id"),
            )
            # PAYG 数量必须附带 usage evidence，避免把模拟值误当成无来源输入。
            usage = BillableUsageSnapshot(
                {name: Decimal(value) for name, value in payload["quantities"].items()},
                evidence=payload["usage_evidence"],
            )
            # 调用 calculate_payg 获取 valuation，供后续业务分支继续处理。
            valuation = snapshot.calculate_payg(
                usage,
                collection_id=payload["collection_id"],
                service_tier=payload["service_tier"],
                occurred_at=payload.get("occurred_at") or utc_now(),
            )
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 用 payload 守住此处前置约束，不满足合法路径时立即拒绝继续
            if payload["quantities"]:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ApiBoundaryError(
                    "invalid_request",
                    "EXEMPT simulation forbids billable quantities",
                )
            # 调用 calculate_exempt 获取 valuation，供后续业务分支继续处理。
            valuation = snapshot.calculate_exempt()
        # 实际账单证据只用于成本展示，不参与治理估值结果和规则状态。
        actual_payload = payload.get("actual_billing_evidence")
        # 准备 actual，作为当前流程的中间状态或输出数据。
        actual = ActualBillingEvidence(**actual_payload) if actual_payload else None
        # 同时返回治理估值和实际账单证据，并明确两者不会互相污染。
        return response(
            request,
            {
                "valuation": valuation.to_json(),
                "actual_billing_evidence": actual.to_json() if actual else None,
                "actual_bill_affects_governance": False,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 四种计费模式的输入错误和领域异常统一映射到 API 契约。
        return _pricing_error(request, exc)


# 业务意图：Validate and atomically freeze a whole provider-native rule version.
@router.post("/publication/preview", response_model=ApiEnvelope[PublicationPreview])
async def preview_publication(
    payload: PublicationSelection,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Confirm selected draft contents and current published baselines without writes."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Require the union of selected resources' publication capabilities before revealing any contents.
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 依据 payload.catalog_id 区分处理路径，保证 preview_publication 只执行适用分支
        if payload.catalog_id is not None:
            # 调用 _require_catalog_publish 完成 preview_publication 此阶段的边界操作
            _require_catalog_publish(current_user, owner)
        # 依据 payload.rule_id 区分处理路径，保证 preview_publication 只执行适用分支
        if payload.rule_id is not None:
            # 调用 _require_capability 完成 preview_publication 此阶段的边界操作
            _require_capability(current_user, owner, "publish")
        # 异步调用完成后保留 data，供 preview_publication 后续步骤使用
        data = await PricingPublicationService(db).preview(owner, current_user.id, payload)
        # Explicitly release the preview gate; it does not publish or retain a transaction across HTTP requests.
        await db.rollback()
        # 将 response、request、data 交还调用方，作为 preview_publication 的处理结果
        return response(request, data)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # Preview errors never leave a pending lock or partial change in the request session.
        await db.rollback()
        # 将 _pricing_error、request、exc 交还调用方，作为 preview_publication 的处理结果
        return _pricing_error(request, exc)


@router.post("/publication/publish", response_model=ApiEnvelope[PublicationResult])
async def publish_publication(
    payload: PublicationApply,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Publish every selected change together, or leave all published facts unchanged."""
    # Once COMMIT starts, a transport error cannot prove whether the database committed.
    commit_started = False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Catalog and rule permissions remain independent even though their current role maps coincide.
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 依据 payload.catalog_id 区分处理路径，保证 publish_publication 只执行适用分支
        if payload.catalog_id is not None:
            # 调用 _require_catalog_publish 完成 publish_publication 此阶段的边界操作
            _require_catalog_publish(current_user, owner)
        # 依据 payload.rule_id 区分处理路径，保证 publish_publication 只执行适用分支
        if payload.rule_id is not None:
            # 调用 _require_capability 完成 publish_publication 此阶段的边界操作
            _require_capability(current_user, owner, "publish")
        # 异步调用完成后保留 data，供 publish_publication 后续步骤使用
        data = await PricingPublicationService(db).publish(owner, current_user.id, payload)
        # Prepare the response before the single commit, avoiding a post-commit refresh failure presented as rollback.
        result = response(request, data)
        # 保存 commit_started 的阶段状态，供 publish_publication 后续判断与输出复用
        commit_started = True
        # 提交事务，使本次数据库变更生效
        await db.commit()
        # 将 result 交还调用方，作为 publish_publication 的处理结果
        return result
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception as exc:
        # Rollback releases an uncommitted transaction; it cannot undo or disprove an acknowledged-lost COMMIT.
        with suppress(Exception):
            # 回滚事务，撤销尚未提交的数据库变更
            await db.rollback()
        # 根据 commit_started、isinstance、exc、ApiBoundaryError、PricingRuleAdminE… 识别可提前完成的路径，避免继续执行后续步骤
        if not commit_started and isinstance(exc, (ApiBoundaryError, PricingRuleAdminError, GovernancePricingError)):
            # 将 _pricing_error、request、exc 交还调用方，作为 publish_publication 的处理结果
            return _pricing_error(request, exc)
        # Unexpected failures never expose database/driver details or claim that a committed pair was rolled back.
        return error_response(request, ApiBoundaryError("pricing_publication_uncertain", status_code=503))


@router.post("/{rule_id}/publish", response_model=ApiEnvelope[PricingRuleRead])
async def publish_pricing_rule(
    rule_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Validate and atomically freeze a whole provider-native rule version."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 发布要求发布权限，并锁定目标草稿以保证校验和冻结原子化。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_capability 完成当前阶段的外部交互或状态处理。
        _require_capability(current_user, owner, "publish")
        # 调用 GovernancePricingAdminService 获取 service，供后续业务分支继续处理。
        # Lock the shared publication gate before any rule row, matching admission lock order.
        await lock_pricing_configuration(db, owner, publish=True)
        # 经 GovernancePricingAdminService 取得 service，供 publish_pricing_rule 后续步骤使用
        service = GovernancePricingAdminService(db)
        # 调用 rule_for_enterprise 获取 row，供后续业务分支继续处理。
        row = await service.rule_for_enterprise(rule_id, enterprise_id=owner, lock=True)
        # 服务层一次性校验完整聚合并写入发布者与发布时间。
        await service.publish(
            row,
            publisher_user_id=positive_int(current_user.id, "user_id"),
            published_at=utc_now(),
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, _rule_public(row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 发布失败不能泄露内部异常，客户端只接收稳定的规则错误码。
        return _pricing_error(request, exc)


# 业务意图：Retire future resolution without mutating frozen historical evidence.
@router.post("/{rule_id}/retire", response_model=ApiEnvelope[PricingRuleRead])
async def retire_pricing_rule(
    rule_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Retire future resolution without mutating frozen historical evidence."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 退休操作同样需要发布权限并锁定版本，避免与并发发布交错。
        owner = resolve_catalog_enterprise_id(current_user, enterprise_id)
        # 调用 _require_capability 完成当前阶段的外部交互或状态处理。
        _require_capability(current_user, owner, "publish")
        # 调用 GovernancePricingAdminService 获取 service，供后续业务分支继续处理。
        # Lock the shared publication gate before any rule row, matching admission lock order.
        await lock_pricing_configuration(db, owner, publish=True)
        # 经 GovernancePricingAdminService 取得 service，供 retire_pricing_rule 后续步骤使用
        service = GovernancePricingAdminService(db)
        # 调用 rule_for_enterprise 获取 row，供后续业务分支继续处理。
        row = await service.rule_for_enterprise(rule_id, enterprise_id=owner, lock=True)
        # 只有已发布版本可以退休，草稿必须先完成完整发布校验。
        if row.status != "published":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise PricingRuleAdminError("pricing_rule_not_published")
        # 退休只影响未来解析，保留已冻结的历史证据并递增版本号。
        row.status = "retired"
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, _rule_public(row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 退休冲突和持久化错误沿用统一错误边界。
        return _pricing_error(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
