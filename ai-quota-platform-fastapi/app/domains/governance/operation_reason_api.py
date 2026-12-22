"""Operation reason management and business-option API."""

# 模块说明：实现 operation_reason_api 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user, require_admin_or_enterprise_owner

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import _current_language

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import commit, json_value, request_id, response

# 复用共享边界 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import (
    GovernanceError,
    OperationReasonNotePolicy,
    OperationReasonScene,
    OperationReasonStatus,
)

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import OperationReasonCode

# 复用共享边界 app.domains.governance.operation_reason_service，避免在本模块复制其规则
from app.domains.governance.operation_reason_service import OperationReasonService

# 复用共享边界 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用共享边界 app.domains.governance.schemas，避免在本模块复制其规则
from app.domains.governance.schemas import (
    OperationReasonCreate,
    OperationReasonOptionRead,
    OperationReasonPageRead,
    OperationReasonRead,
    OperationReasonSceneRead,
    OperationReasonUpdate,
)

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import resolve_error_message


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/operation-reasons", tags=["Operation Reasons"])


# 业务意图：Convert a governance error to the shared traceable envelope.
def _error(request: Request, exc: GovernanceError) -> JSONResponse:
    """Convert a governance error to the shared traceable envelope."""
    # 错误码先经过当前语言解析，details/retryable 保留给前端和自动重试逻辑。
    trace_id = request_id(request)
    # 调用 resolve_error_message 获取 message，供后续业务分支继续处理。
    message = resolve_error_message(
        exc.code,
        lang=_current_language.get(None),
        fallback=exc.message,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.status_code,
            "message": message,
            "data": {
                "error_code": exc.code,
                "details": json_value(exc.details),
                "retryable": exc.retryable,
            },
            "request_id": trace_id,
        },
        headers={"X-Trace-ID": trace_id},
    )


# 业务意图：Build the operation reason service for one request transaction.
def _service(db: AsyncSession) -> OperationReasonService:
    """Build the operation reason service for one request transaction."""
    # 每个请求使用当前 session 构造租户安全的原因字典服务。
    return OperationReasonService(SqlAlchemyGovernanceRepository(db))


# 业务意图：Serialize one reason without exposing the generated uniqueness key.
def _read(model: OperationReasonCode) -> dict[str, object]:
    """Serialize one reason without exposing the generated uniqueness key."""
    # 读模型显式控制 API 字段，不把数据库内部唯一键带给客户端。
    return OperationReasonRead.model_validate(model).model_dump(mode="json")


# 业务意图：Choose English when requested and available, otherwise Chinese.
def _language_name(request: Request, model: OperationReasonCode) -> str:
    """Choose English when requested and available, otherwise Chinese."""
    # 调用 lower 获取 language，供后续业务分支继续处理。
    language = request.headers.get("Accept-Language", "").lower()
    # 调用 getattr 获取 name_en，供后续业务分支继续处理。
    name_en = getattr(model, "name_en", None)
    # 英文请求只有在字典项提供英文名时切换，否则回退中文保证始终有展示值。
    return name_en if language.startswith("en") and name_en else str(model.name_zh_cn)


# 业务意图：Return the nine code-defined operation reason scenes to any signed-in user.
@router.get("/scenes")
async def list_operation_reason_scenes(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return the nine code-defined operation reason scenes to any signed-in user."""
    # 清理不再需要的状态或资源，避免残留影响后续流程。
    del current_user
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = [
        OperationReasonSceneRead(
            code=scene,
            label_key=f"operationReasons.scenes.{scene.value}",
        ).model_dump(mode="json")
        for scene in OperationReasonScene
    ]
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(request, items)


# 业务意图：List reasons for an explicitly resolved enterprise management scope.
@router.get("")
async def list_operation_reasons(
    request: Request,
    enterprise_id: int | None = Query(default=None, gt=0),
    scene: OperationReasonScene | None = Query(default=None),
    status: OperationReasonStatus | None = Query(default=None),
    keyword: str | None = Query(default=None, max_length=128),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """List reasons for an explicitly resolved enterprise management scope."""
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(db)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 管理列表必须先解析显式企业范围，再把过滤和分页交给 service/repository。
        target = service.target_enterprise_id(current_user, enterprise_id)
        # 调用 list_reasons 获取 (rows, total)，供后续业务分支继续处理。
        rows, total = await service.list_reasons(
            target,
            scene=scene,
            status=status,
            keyword=keyword,
            page=page,
            per_page=per_page,
        )
        # 调用 model_dump 获取 data，供后续业务分支继续处理。
        data = OperationReasonPageRead(
            items=[OperationReasonRead.model_validate(row) for row in rows],
            page=page,
            per_page=per_page,
            total=total,
        ).model_dump(mode="json")
        # 统一响应携带分页数据和 request trace id。
        return response(request, data)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 领域校验失败时不提交当前 session 的可能变更。
        return _error(request, exc)


# 业务意图：Return active options to any signed-in role within its own enterprise.
@router.get("/options")
async def list_operation_reason_options(
    request: Request,
    scene: OperationReasonScene = Query(...),
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return active options to any signed-in role within its own enterprise."""
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(db)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # options 只解析当前角色可用的企业范围和指定场景。
        target = service.target_enterprise_id(current_user, enterprise_id)
        # 调用 options 获取 rows，供后续业务分支继续处理。
        rows = await service.options(target, scene)
        # 每一项按 Accept-Language 选择展示名，但 code/id 保持稳定。
        items = [
            OperationReasonOptionRead(
                id=row.id,
                code=row.code,
                name=_language_name(request, row),
                description=row.description,
                note_policy=OperationReasonNotePolicy(row.note_policy),
                is_default=row.is_default,
                sort_order=row.sort_order,
            ).model_dump(mode="json")
            for row in rows
        ]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, items)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 选项读取错误仍返回可定位的治理错误码。
        return _error(request, exc)


# 业务意图：Create one dictionary item; no delete endpoint exists by design.
@router.post("")
async def create_operation_reason(
    request: Request,
    body: OperationReasonCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """Create one dictionary item; no delete endpoint exists by design."""
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(db)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 创建先解析企业，再由 service 处理默认项迁移和唯一性。
        target = service.target_enterprise_id(current_user, body.enterprise_id)
        # 调用 create 获取 model，供后续业务分支继续处理。
        model = await service.create(target, body, actor_user_id=current_user.id)
        # 调用 log 完成当前阶段的外部交互或状态处理。
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=target,
            action="operation_reason.create",
            target_type="operation_reason",
            target_id=model.id,
            detail={"after": service._snapshot(model)},
            is_privileged=True,
        )
        # 审计记录与原因项在同一事务中提交，便于追踪默认项变化。
        await commit(db, model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, _read(model), status_code=201)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 创建失败显式回滚，避免默认项迁移留下半成品。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 业务意图：Update mutable fields with optimistic locking and one audit record.
@router.patch("/{reason_id}")
async def update_operation_reason(
    reason_id: int,
    request: Request,
    body: OperationReasonUpdate,
    enterprise_id: int | None = Query(default=None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin_or_enterprise_owner),
) -> JSONResponse:
    """Update mutable fields with optimistic locking and one audit record."""
    # 调用 _service 获取 service，供后续业务分支继续处理。
    service = _service(db)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 更新以目标企业和 expected_version 开始，防止跨租户或覆盖并发修改。
        target = service.target_enterprise_id(current_user, enterprise_id)
        # 调用 update 获取 (model, before, after)，供后续业务分支继续处理。
        model, before, after = await service.update(
            target,
            reason_id,
            body,
            actor_user_id=current_user.id,
        )
        # 调用 changed_fields 获取 changed_fields，供后续业务分支继续处理。
        changed_fields = service.changed_fields(before, after)
        # 审计同时保存 before/after 和版本变化，支持原因字典回溯。
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=target,
            action="operation_reason.update",
            target_type="operation_reason",
            target_id=model.id,
            detail={
                "scene": model.scene,
                "code": model.code,
                "changed_fields": changed_fields,
                "before": before,
                "after": after,
                "old_version": before["version"],
                "new_version": after["version"],
            },
            is_privileged=True,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db, model)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, _read(model))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except GovernanceError as exc:
        # 乐观锁/默认项冲突时回滚所有本次更新。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(request, exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
