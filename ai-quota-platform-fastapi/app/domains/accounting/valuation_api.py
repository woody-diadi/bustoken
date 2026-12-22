"""Administration API for database-backed QUOTA-EQ valuation settings."""

# 模块说明：实现 valuation_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.valuation_models，避免在本模块复制其规则
from app.domains.accounting.valuation_models import QuotaEqValuationPolicy

# 复用共享边界 app.domains.accounting.valuation_schemas，避免在本模块复制其规则
from app.domains.accounting.valuation_schemas import (
    ApiEnvelope,
    ConversionRateCreate,
    ConversionRateRead,
    ValuationPolicyRead,
    ValuationPolicyWrite,
    ValuationSettingsRead,
)

# 复用共享边界 app.domains.accounting.valuation_service，避免在本模块复制其规则
from app.domains.accounting.valuation_service import (
    QuotaEqValuationService,
    ValuationConfigurationError,
)

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import commit, error_response, public_model, response

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/quota-eq-valuation", tags=["QUOTA-EQ Valuation"])


# 业务意图：判断 方法 _is_admin 对应的状态或输入是否满足当前领域条件。
def _is_admin(user: User) -> bool:
    # 估值策略属于部署级配置，只允许平台 admin 修改。
    """判断 方法 _is_admin 对应的状态或输入是否满足当前领域条件。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return getattr(user, "role", None) == "admin"


# 业务意图：处理 方法 _error 对应的领域操作、校验或转换。
def _error(request: Request, exc: Exception) -> JSONResponse:
    # 已知配置异常保留稳定 code/status，便于前端区分锁定、缺失和冲突。
    """处理 方法 _error 对应的领域操作、校验或转换。"""
    # 根据 isinstance(exc, ValuationConfigurationError) 选择对应业务分支。
    if isinstance(exc, ValuationConfigurationError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(
            request,
            exc.code,
            exc.code.replace("_", " "),
            exc.status_code,
        )
    # 未分类异常统一收敛为配置操作失败，避免暴露内部堆栈。
    return error_response(
        request,
        "quota_eq_valuation_operation_failed",
        str(exc),
        400,
    )


# 业务意图：Read the policy and all published/retired conversion versions.
@router.get("", response_model=ApiEnvelope[ValuationSettingsRead])
async def read_valuation_settings(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Read the policy and all published/retired conversion versions."""

    # 读取接口不依赖用户对象，但仍经过统一认证依赖以保持 API 边界一致。
    del current_user
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 QuotaEqValuationService 获取 service，供后续业务分支继续处理。
        service = QuotaEqValuationService(db)
        # 调用 get 获取 policy，供后续业务分支继续处理。
        policy = await db.get(QuotaEqValuationPolicy, 1)
        # 策略尚未初始化时没有可列出的汇率版本，返回空集合而非伪造默认配置。
        rates = await service.list_rates() if policy is not None else ()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "policy": public_model(policy) if policy is not None else None,
                "rates": [public_model(item) for item in rates],
                "same_currency_rate": "1",
            },
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 读取和配置错误使用同一个稳定响应映射。
        return _error(request, exc)


# 业务意图：Initialize or update the deployment QUOTA-EQ base currency.
@router.put("/policy", response_model=ApiEnvelope[ValuationPolicyRead])
async def write_valuation_policy(
    request: Request,
    body: ValuationPolicyWrite = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Initialize or update the deployment QUOTA-EQ base currency."""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 写入策略前再次检查 admin，避免仅依赖路由层的认证存在性。
        if not _is_admin(current_user):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError(
                "auth_permission_denied",
                status_code=403,
            )
        # 调用 QuotaEqValuationService 获取 service，供后续业务分支继续处理。
        service = QuotaEqValuationService(db)
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = await db.get(QuotaEqValuationPolicy, 1)
        # 首次写入初始化 singleton；已有策略走锁定/已有汇率校验的更新路径。
        if existing is None:
            # 调用 initialize_policy 获取 policy，供后续业务分支继续处理。
            policy = await service.initialize_policy(
                quota_eq_currency=body.quota_eq_currency,
                user_id=int(current_user.id),
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 update_policy 获取 policy，供后续业务分支继续处理。
            policy = await service.update_policy(
                quota_eq_currency=body.quota_eq_currency,
                user_id=int(current_user.id),
            )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, policy)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(policy))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 基准已锁定或权限不足时转换为公开配置错误。
        return _error(request, exc)


# 业务意图：Publish one immutable cross-currency conversion-rate version.
@router.post("/rates", response_model=ApiEnvelope[ConversionRateRead])
async def publish_conversion_rate(
    request: Request,
    body: ConversionRateCreate = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Publish one immutable cross-currency conversion-rate version."""

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 汇率发布同样是部署级写操作，只允许 admin 创建新版本。
        if not _is_admin(current_user):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValuationConfigurationError(
                "auth_permission_denied",
                status_code=403,
            )
        # 调用 publish_rate 获取 row，供后续业务分支继续处理。
        row = await QuotaEqValuationService(db).publish_rate(
            source_currency=body.source_currency,
            rate=body.rate,
            effective_from=body.effective_from,
            source_reference=body.source_reference,
            user_id=int(current_user.id),
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 发布冲突、币种错误和数据库异常统一走配置边界。
        return _error(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
