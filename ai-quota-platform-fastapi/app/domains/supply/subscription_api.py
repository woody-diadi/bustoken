"""供应商订阅产品与账户绑定管理 API。"""

# 模块说明：实现 subscription_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Any 依赖，使 subscription_api 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.valuation_service，避免在本模块复制其规则
from app.domains.accounting.valuation_service import ValuationConfigurationError

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import commit, error_response, public_model, response, utc_now

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import role_has_capability

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import (
    ProviderSubscriptionProduct,
    ProviderSubscriptionProductVersion,
)

# 复用共享边界 app.domains.supply.subscription_schemas，避免在本模块复制其规则
from app.domains.supply.subscription_schemas import (
    ApiEnvelope,
    PageData,
    SubscriptionAccountBind,
    SubscriptionAccountBindingRead,
    SubscriptionProductCreate,
    SubscriptionProductDetailRead,
    SubscriptionProductPublish,
    SubscriptionProductPublishRead,
    SubscriptionProductRead,
    SubscriptionProductVersionCreate,
    SubscriptionProductVersionRead,
)

# 复用共享边界 app.domains.supply.subscription_service，避免在本模块复制其规则
from app.domains.supply.subscription_service import (
    SubscriptionProductError,
    SubscriptionProductService,
)


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Subscription Products"])


# 业务意图：解析一个企业范围，并禁止非管理员越权覆盖范围。
def _owner(user: User, requested: int | None) -> int:
    """解析一个企业范围，并禁止非管理员越权覆盖范围。"""

    # 管理员必须显式选择企业，避免把跨企业操作误落到默认范围。
    if user.role == "admin":
        # 缺少 enterprise_id 时无法确定本次管理目标，返回 400。
        if requested is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "enterprise_selection_required",
                status_code=400,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return requested
    # 非管理员必须已有企业归属，否则不能访问企业级订阅产品。
    if user.enterprise_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SubscriptionProductError(
            "enterprise_scope_missing",
            status_code=403,
        )
    # 非管理员若显式请求其他企业，拒绝范围覆盖并返回 403。
    if requested is not None and requested != user.enterprise_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SubscriptionProductError("permission_denied", status_code=403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(user.enterprise_id)


# 业务意图：校验订阅能力，供应管理权限同时允许读取产品。
def _require(user: User, capability: str) -> None:
    """校验订阅能力，供应管理权限同时允许读取产品。"""
    # 根据 role_has_capability(str(user.role), capability) 选择对应业务分支。
    if role_has_capability(str(user.role), capability):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 根据 capability == 'supply:read' and role_has_capability(str(user.role), 'supply:manag… 选择对应业务分支。
    if capability == "supply:read" and role_has_capability(str(user.role), "supply:manage"):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 显式终止当前流程并向上层传递可识别的错误。
    raise SubscriptionProductError(
        "auth_permission_denied",
        status_code=403,
    )


# 业务意图：将 Pydantic 请求体转换为端点使用的可变字典。
def _payload(body: Any) -> dict[str, Any]:
    """将 Pydantic 请求体转换为端点使用的可变字典。"""
    # 调用 model_dump 获取 value，供后续业务分支继续处理。
    value = body.model_dump(mode="python")
    # 非字典模型结果无法安全展开到 service 参数，统一按请求错误结束。
    if not isinstance(value, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise SubscriptionProductError("invalid_request", status_code=400)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：将订阅业务错误或未知异常转换为统一 API 响应。
def _error(request: Request, exc: Exception) -> JSONResponse:
    """将订阅业务错误或未知异常转换为统一 API 响应。"""
    # 已知业务错误使用其稳定 code/status；其他异常只取可选 code 并按 400 返回。
    if isinstance(exc, (SubscriptionProductError, ValuationConfigurationError)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(
            request,
            exc.code,
            exc.code.replace("_", " "),
            exc.status_code,
        )
    # 调用 str 获取 code，供后续业务分支继续处理。
    code = str(getattr(exc, "code", "subscription_product_operation_failed"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error_response(request, code, code.replace("_", " "), 400)


# 业务意图：分页列出账户表单可用的企业产品。
@router.get(
    "/subscription-products",
    response_model=ApiEnvelope[PageData[SubscriptionProductRead]],
)
async def list_subscription_products(
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    provider_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """分页列出账户表单可用的企业产品。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 先解析企业范围和读取权限，再拼接可选筛选条件。
        owner = _owner(current_user, enterprise_id)
        # 调用 _require 完成当前阶段的外部交互或状态处理。
        _require(current_user, "supply:read")
        # 准备 conditions，作为当前流程的中间状态或输出数据。
        conditions = [ProviderSubscriptionProduct.enterprise_id == owner]
        # provider_id 只在调用方提供时加入查询条件。
        if provider_id is not None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(ProviderSubscriptionProduct.provider_id == provider_id)
        # 统一订阅后只按企业和供应商分页，不再按原生计费类型拆分列表。
        total = int(
            await db.scalar(select(func.count()).select_from(ProviderSubscriptionProduct).where(*conditions)) or 0
        )
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(ProviderSubscriptionProduct)
                    .where(*conditions)
                    .order_by(ProviderSubscriptionProduct.provider_id, ProviderSubscriptionProduct.code)
                    .offset((page - 1) * per_page)
                    .limit(per_page)
                )
            )
            .scalars()
            .all()
        )
        # 准备 published_by_product，作为当前流程的中间状态或输出数据。
        published_by_product: dict[int, ProviderSubscriptionProductVersion] = {}
        # 空页不需要查询已发布版本；有产品行时才批量加载并建立最新版本映射。
        if rows:
            # 调用 list 获取 published_versions，供后续业务分支继续处理。
            published_versions = list(
                (
                    await db.execute(
                        select(ProviderSubscriptionProductVersion)
                        .where(
                            ProviderSubscriptionProductVersion.product_id.in_([int(item.id) for item in rows]),
                            ProviderSubscriptionProductVersion.status == "published",
                        )
                        .order_by(
                            ProviderSubscriptionProductVersion.product_id,
                            ProviderSubscriptionProductVersion.version_no.desc(),
                        )
                    )
                )
                .scalars()
                .all()
            )
            # 查询按产品和版本倒序排列，setdefault 保留每个产品的最新已发布版本。
            for version in published_versions:
                # 调用 setdefault 完成当前阶段的外部交互或状态处理。
                published_by_product.setdefault(int(version.product_id), version)
        # 端点成功返回分页数据；产品没有已发布版本时 published_version 保持 None。
        return response(
            request,
            {
                "items": [
                    {
                        **public_model(item),
                        "published_version": (
                            public_model(published_by_product[int(item.id)])
                            if int(item.id) in published_by_product
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else None
                        ),
                    }
                    for item in rows
                ],
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 范围、权限、数据库和序列化异常统一交给 _error 处理。
        return _error(request, exc)


# 业务意图：读取一个产品及其全部不可变商业版本。
@router.get(
    "/subscription-products/{product_id}",
    response_model=ApiEnvelope[SubscriptionProductDetailRead],
)
async def read_subscription_product(
    product_id: int,
    request: Request,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """读取一个产品及其全部不可变商业版本。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 读取端点仍需先确定企业范围并检查只读能力。
        owner = _owner(current_user, enterprise_id)
        # 调用 _require 完成当前阶段的外部交互或状态处理。
        _require(current_user, "supply:read")
        # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
        service = SubscriptionProductService(db)
        # 调用 product 获取 product，供后续业务分支继续处理。
        product = await service.product(product_id, enterprise_id=owner)
        # 调用 versions 获取 versions，供后续业务分支继续处理。
        versions = await service.versions(product_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "product": public_model(product),
                "versions": [public_model(item) for item in versions],
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 已知业务错误和未知异常都转换为统一错误响应。
        return _error(request, exc)


# 业务意图：在一个供应商下创建产品身份。
@router.post(
    "/subscription-products",
    response_model=ApiEnvelope[SubscriptionProductRead],
)
async def create_subscription_product(
    request: Request,
    body: SubscriptionProductCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """在一个供应商下创建产品身份。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 从请求体取出企业范围后校验管理权限，剩余字段交给 service 校验。
        payload = _payload(body)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, payload.pop("enterprise_id", None))
        # 调用 _require 完成当前阶段的外部交互或状态处理。
        _require(current_user, "supply:manage")
        # 调用 create_product 获取 row，供后续业务分支继续处理。
        row = await SubscriptionProductService(db).create_product(
            enterprise_id=owner,
            user_id=int(current_user.id),
            **payload,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 创建失败时由统一错误转换保留稳定业务 code。
        return _error(request, exc)


# 业务意图：创建产品版本草稿，但暂不冻结汇率换算。
@router.post(
    "/subscription-products/{product_id}/versions",
    response_model=ApiEnvelope[SubscriptionProductVersionRead],
)
async def create_subscription_product_version(
    product_id: int,
    request: Request,
    body: SubscriptionProductVersionCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """创建产品版本草稿，但暂不冻结汇率换算。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 先读取并锁定产品，再由 service 校验版本形状并生成草稿。
        payload = _payload(body)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, payload.pop("enterprise_id", None))
        # 调用 _require 完成当前阶段的外部交互或状态处理。
        _require(current_user, "supply:manage")
        # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
        service = SubscriptionProductService(db)
        # 调用 product 获取 product，供后续业务分支继续处理。
        product = await service.product(product_id, enterprise_id=owner, lock=True)
        # 调用 create_version 获取 row，供后续业务分支继续处理。
        row = await service.create_version(
            product,
            payload=payload,
            user_id=int(current_user.id),
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 产品不存在、范围不符或版本字段非法均走统一错误出口。
        return _error(request, exc)


# 业务意图：发布商业条款，并按选项为所有已绑定账户安排版本。
@router.post(
    "/subscription-products/{product_id}/versions/{version_id}/publish",
    response_model=ApiEnvelope[SubscriptionProductPublishRead],
)
async def publish_subscription_product_version(
    product_id: int,
    version_id: int,
    request: Request,
    body: SubscriptionProductPublish = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """发布商业条款，并按选项为所有已绑定账户安排版本。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 发布前锁定产品和版本，避免并发修改商业条款。
        payload = _payload(body)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, payload.pop("enterprise_id", None))
        # 调用 _require 完成当前阶段的外部交互或状态处理。
        _require(current_user, "supply:manage")
        # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
        service = SubscriptionProductService(db)
        # 调用 product 获取 product，供后续业务分支继续处理。
        product = await service.product(product_id, enterprise_id=owner, lock=True)
        # 调用 product_version 获取 version，供后续业务分支继续处理。
        version = await service.product_version(
            version_id,
            enterprise_id=owner,
            lock=True,
        )
        # 调用 publish_version 获取 (version, bindings)，供后续业务分支继续处理。
        version, bindings = await service.publish_version(
            product,
            version,
            user_id=int(current_user.id),
            published_at=utc_now(),
            **payload,
        )
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = {
            "version": public_model(version),
            "synchronized_accounts": len(bindings),
        }
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, result)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 发布涉及多个写入；任一异常都回滚整个事务后再返回错误。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：将一个账户绑定到已发布产品版本及激活策略。
@router.put(
    "/provider-accounts/{account_id}/subscription-product",
    response_model=ApiEnvelope[SubscriptionAccountBindingRead],
)
async def bind_account_subscription_product(
    account_id: int,
    request: Request,
    body: SubscriptionAccountBind = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """将一个账户绑定到已发布产品版本及激活策略。"""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 解析范围和权限后锁定账户行，保证绑定期间账户状态不被并发修改。
        payload = _payload(body)
        # 调用 _owner 获取 owner，供后续业务分支继续处理。
        owner = _owner(current_user, payload.pop("enterprise_id", None))
        # 调用 _require 完成当前阶段的外部交互或状态处理。
        _require(current_user, "supply:manage")
        # 调用 scalar_one_or_none 获取 account，供后续业务分支继续处理。
        account = (
            await db.execute(
                select(ProviderAccount)
                .where(
                    ProviderAccount.id == account_id,
                    ProviderAccount.enterprise_id == owner,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 账户不存在或不属于当前企业时以 404 结束，不查询产品版本。
        if account is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise SubscriptionProductError(
                "provider_account_not_found",
                status_code=404,
            )
        # 调用 SubscriptionProductService 获取 service，供后续业务分支继续处理。
        service = SubscriptionProductService(db)
        # 调用 product 获取 product，供后续业务分支继续处理。
        product = await service.product(
            int(payload.pop("subscription_product_id")),
            enterprise_id=owner,
        )
        # 调用 latest_published_version 获取 version，供后续业务分支继续处理。
        version = await service.latest_published_version(
            int(product.id),
            enterprise_id=owner,
        )
        # 调用 str 获取 activation_mode，供后续业务分支继续处理。
        activation_mode = str(payload.pop("activation_mode"))
        # 调用 bind_account 获取 cost_version，供后续业务分支继续处理。
        cost_version = await service.bind_account(
            account,
            product,
            version,
            user_id=int(current_user.id),
            activation_mode=activation_mode,
            at=utc_now(),
            **payload,
        )
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = {
            "account_id": int(account.id),
            "product_id": int(product.id),
            "subscription_product_version_id": int(version.id),
            "cost_version_id": int(cost_version.id),
            "effective_from": cost_version.effective_from,
            "activation_mode": activation_mode,
        }
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, result)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 绑定失败可能已创建草稿/周期，必须回滚后再统一返回错误。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
