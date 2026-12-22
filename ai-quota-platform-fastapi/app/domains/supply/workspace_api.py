"""HTTP boundary for provider configuration workspaces."""

# 模块说明：实现 workspace_api 的职责、边界和可观察行为。

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, error_response, public_model, response

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import role_has_capability

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import _enterprise_id

# 复用共享边界 app.domains.supply.workspace_models，避免在本模块复制其规则
from app.domains.supply.workspace_models import ProviderConfigurationDraft, ProviderConfigurationOperation

# 复用共享边界 app.domains.supply.workspace_query，避免在本模块复制其规则
from app.domains.supply.workspace_query import workspace_state

# 复用共享边界 app.domains.supply.workspace_readiness，避免在本模块复制其规则
from app.domains.supply.workspace_readiness import workspace_readiness

# 复用共享边界 app.domains.supply.workspace_schemas，避免在本模块复制其规则
from app.domains.supply.workspace_schemas import (
    WorkspaceApplyInput,
    WorkspaceDraftInput,
    WorkspacePayload,
    WorkspacePreviewInput,
    WorkspaceReadinessInput,
)

# 复用共享边界 app.domains.supply.workspace_service，避免在本模块复制其规则
from app.domains.supply.workspace_service import ProviderWorkspaceService


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/providers/{provider_id}/configuration-workspace", tags=["Provider configuration"])


# 业务意图：Enforce supply and pricing capabilities, including on saved drafts.
def authorize(user: User, enterprise_id: int, *, payload: WorkspacePayload | None = None, apply: bool = False) -> None:
    """Enforce supply and pricing capabilities, including on saved drafts."""
    # 用 apply、user.role、payload 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (payload is not None or apply) and user.role == "admin":
        # 终止 authorize 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("enterprise_business_read_only", status_code=403)
    # 调用 _enterprise_id 完成当前阶段的外部交互或状态处理。
    _enterprise_id(user, enterprise_id)
    # 根据 payload is None 选择对应业务分支。
    if payload is None:
        # 准备 allowed，作为当前流程的中间状态或输出数据。
        allowed = role_has_capability(user.role, "supply:read") or role_has_capability(user.role, "supply:manage")
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 role_has_capability 获取 allowed，供后续业务分支继续处理。
        allowed = role_has_capability(user.role, "supply:manage")
        # 根据 payload.pricing or payload.subscription_version_id 选择对应业务分支。
        if payload.pricing or payload.subscription_version_id:
            # 准备 allowed，作为当前流程的中间状态或输出数据。
            allowed = allowed and role_has_capability(
                user.role, "rate_catalog:publish" if apply else "rate_catalog:draft"
            )
    # 根据 not allowed 选择对应业务分支。
    if not allowed:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("auth_permission_denied", status_code=403)


# 业务意图：Construct an authorized application service.
def service(db: AsyncSession, user: User, provider_id: int, enterprise_id: int) -> ProviderWorkspaceService:
    """Construct an authorized application service."""
    # 调用 authorize 完成当前阶段的外部交互或状态处理。
    authorize(user, enterprise_id)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ProviderWorkspaceService(db, enterprise_id, provider_id, user.id, user.role == "admin")


# 业务意图：Roll back errors without leaking SQL or stored configuration.
async def failure(db: AsyncSession, request: Request, exc: Exception) -> JSONResponse:
    """Roll back errors without leaking SQL or stored configuration."""
    # 调用 rollback 完成当前阶段的外部交互或状态处理。
    await db.rollback()
    # 根据 isinstance(exc, ApiBoundaryError) 选择对应业务分支。
    if isinstance(exc, ApiBoundaryError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, exc)
    # 根据 hasattr(exc, 'code') 选择对应业务分支。
    if hasattr(exc, "code"):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error_response(request, str(exc.code), status_code=getattr(exc, "status_code", 409))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return error_response(request, "workspace_apply_failed", status_code=400)


# 业务意图：Read models, account availability and pricing in one enterprise context.
@router.get("")
async def read_provider_workspace(
    provider_id: int,
    request: Request,
    enterprise_id: int = Query(gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Read models, account availability and pricing in one enterprise context."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(user, enterprise_id)
        # 调用 workspace_state 获取 state，供后续业务分支继续处理。
        state = await workspace_state(db, provider_id, enterprise_id)
        # 调用 scalars 获取 drafts，供后续业务分支继续处理。
        drafts = await db.scalars(
            select(ProviderConfigurationDraft)
            .where(
                ProviderConfigurationDraft.provider_id == provider_id,
                ProviderConfigurationDraft.enterprise_id == enterprise_id,
            )
            .order_by(ProviderConfigurationDraft.updated_at.desc())
            .limit(30)
        )
        # 准备 state['drafts']，作为当前流程的中间状态或输出数据。
        state["drafts"] = [public_model(row) for row in drafts.all()]
        # 调用 scalars 获取 operations，供后续业务分支继续处理。
        operations = await db.scalars(
            select(ProviderConfigurationOperation)
            .join(
                ProviderConfigurationDraft,
                ProviderConfigurationDraft.id == ProviderConfigurationOperation.draft_id,
            )
            .where(
                ProviderConfigurationDraft.provider_id == provider_id,
                ProviderConfigurationOperation.enterprise_id == enterprise_id,
            )
            .order_by(ProviderConfigurationOperation.created_at.desc())
            .limit(30)
        )
        # 准备 state['operations']，作为当前流程的中间状态或输出数据。
        state["operations"] = [public_model(row) for row in operations.all()]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, state)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await failure(db, request, exc)


# 业务意图：Persist an editable aggregate without changing live resources.
@router.post("/drafts")
async def save_provider_workspace(
    provider_id: int,
    body: WorkspaceDraftInput,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Persist an editable aggregate without changing live resources."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(user, body.enterprise_id, payload=body.payload)
        # 调用 save 获取 row，供后续业务分支继续处理。
        row = await service(db, user, provider_id, body.enterprise_id).save(body)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 调用 refresh 完成当前阶段的外部交互或状态处理。
        await db.refresh(row)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await failure(db, request, exc)


# 业务意图：Preview actual account outcomes without publishing.
@router.post("/drafts/{draft_id}/preview")
async def preview_provider_workspace(
    provider_id: int,
    draft_id: str,
    body: WorkspacePreviewInput,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Preview actual account outcomes without publishing."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 service 获取 workspace，供后续业务分支继续处理。
        workspace = service(db, user, provider_id, body.enterprise_id)
        # 调用 draft 获取 draft，供后续业务分支继续处理。
        draft = await workspace.draft(draft_id, body.expected_version)
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(user, body.enterprise_id, payload=WorkspacePayload.model_validate(draft.payload))
        # 调用 preview 获取 result，供后续业务分支继续处理。
        result = await workspace.preview(draft_id, body.expected_version)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, result)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await failure(db, request, exc)


# 业务意图：Apply the reviewed revision once and return a durable batch receipt.
@router.post("/drafts/{draft_id}/apply")
async def apply_provider_workspace(
    provider_id: int,
    draft_id: str,
    body: WorkspaceApplyInput,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Apply the reviewed revision once and return a durable batch receipt."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 service 获取 workspace，供后续业务分支继续处理。
        workspace = service(db, user, provider_id, body.enterprise_id)
        # 调用 draft 获取 draft，供后续业务分支继续处理。
        draft = await workspace.draft(draft_id, body.expected_version)
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(user, body.enterprise_id, payload=WorkspacePayload.model_validate(draft.payload), apply=True)
        # 调用 scalar 获取 replay，供后续业务分支继续处理。
        replay = await db.scalar(
            select(ProviderConfigurationOperation)
            .where(ProviderConfigurationOperation.id == body.operation_id)
            .with_for_update()
        )
        # 调用 apply 获取 result，供后续业务分支继续处理。
        result = await workspace.apply(draft_id, body.expected_version, body.operation_id, body.state_digest)
        # 根据 replay is None 选择对应业务分支。
        if replay is None:
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=user.id,
                enterprise_id=body.enterprise_id,
                action="provider_configuration.apply",
                target_type="provider",
                target_id=provider_id,
                is_privileged=True,
                detail={"operation_id": body.operation_id, "draft_id": draft_id, "status": result["status"]},
            )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, result)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await failure(db, request, exc)


# 业务意图：Retrieve receipts without repeating writes.
@router.get("/operations/{operation_id}")
async def read_provider_workspace_operation(
    provider_id: int,
    operation_id: str,
    request: Request,
    enterprise_id: int = Query(gt=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Retrieve receipts without repeating writes."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(user, enterprise_id)
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await db.scalar(
            select(ProviderConfigurationOperation)
            .join(
                ProviderConfigurationDraft,
                ProviderConfigurationDraft.id == ProviderConfigurationOperation.draft_id,
            )
            .where(
                ProviderConfigurationOperation.id == operation_id,
                ProviderConfigurationOperation.enterprise_id == enterprise_id,
                ProviderConfigurationDraft.provider_id == provider_id,
            )
        )
        # 根据 row is None 选择对应业务分支。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("workspace_not_found", status_code=404)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, public_model(row))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await failure(db, request, exc)


# 业务意图：Evaluate saved configuration without making an upstream request.
@router.post("/readiness")
async def check_provider_workspace(
    provider_id: int,
    body: WorkspaceReadinessInput,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Evaluate saved configuration without making an upstream request."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 authorize 完成当前阶段的外部交互或状态处理。
        authorize(user, body.enterprise_id)
        # 调用 workspace_readiness 获取 result，供后续业务分支继续处理。
        result = await workspace_readiness(db, provider_id, body)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, result)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await failure(db, request, exc)
