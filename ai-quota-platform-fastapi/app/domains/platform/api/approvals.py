"""HTTP adapter for approval templates, requests, and pending tasks.

审批模板、申请单与待办任务的 HTTP 适配层。

本模块负责鉴权、可见范围过滤和参数校验，审批状态机与业务落地由 ApprovalService 完成。
写操作不调用 AuditService；通过/驳回会把操作者 IP 与 User-Agent 记入 ApprovalRecord。
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin_or_enterprise_owner
from app.core.response import error, success
from app.domains.costing.contracts import CostingError
from app.domains.governance.contracts import GovernanceError
from app.domains.platform.models.approval_request import ApprovalRequest
from app.domains.platform.models.approval_template import ApprovalTemplate
from app.domains.platform.schemas.approval import (
    ApprovalAction,
    ApprovalRequestCreate,
    FundingRequest,
    TemplateCreate,
    TemplateToggleActive,
    TemplateUpdate,
)
from app.domains.platform.services.approval_policy import BUILTINS, approval_scope, public_request, workflow_state
from app.domains.platform.services.approval_service import ApprovalError, ApprovalService
from app.domains.platform.services.licensing_enforcement import require_components


router = APIRouter(prefix="/api/v1/approval", tags=["审批工作流"])


def _template_scope(user):
    """构造当前用户可见的审批模板过滤条件。

    管理员不加范围限制；其他用户不能看 `is_admin_only` 模板，
    且仅能看系统级或本企业的企业级模板。

    Args:
        user: 当前登录用户。

    Returns:
        供 SQLAlchemy `where` 展开的条件列表；管理员返回空列表表示不追加范围条件。
    """
    if user.is_admin():
        return []
    return [
        ApprovalTemplate.is_admin_only.is_(False),
        or_(
            ApprovalTemplate.scope_type == "system",
            and_(
                ApprovalTemplate.scope_type == "enterprise",
                ApprovalTemplate.enterprise_id == user.enterprise_id,
            ),
        ),
    ]


def _template_manage_scope(user):
    """Return the scope in which the current user may mutate templates.

    返回当前用户可修改模板的过滤条件。

    管理员可改全部未删除模板；企业主只能改本企业、非仅管理员、`scope_type=enterprise` 的模板，
    不能改系统级模板。

    Args:
        user: 当前登录用户。

    Returns:
        供 SQLAlchemy `where` 展开的条件列表。
    """
    if user.is_admin():
        return []
    return [
        ApprovalTemplate.is_admin_only.is_(False),
        ApprovalTemplate.scope_type == "enterprise",
        ApprovalTemplate.enterprise_id == user.enterprise_id,
    ]


async def _template(db: AsyncSession, template_id: int, user) -> ApprovalTemplate | None:
    """按可见范围加载未删除的审批模板。

    Args:
        db: 异步数据库会话。
        template_id: 模板 ID。
        user: 当前登录用户，用于套用 `_template_scope`。

    Returns:
        模板实体；越权或已删除时返回 None。
    """
    template: ApprovalTemplate | None = await db.scalar(
        select(ApprovalTemplate).where(
            ApprovalTemplate.id == template_id,
            ApprovalTemplate.deleted_at.is_(None),
            ApprovalTemplate.biz_type.not_in(tuple(BUILTINS)),
            *_template_scope(user),
        )
    )
    return template


async def _request(db: AsyncSession, request_id: int, user) -> ApprovalRequest | None:
    """Apply the same resource scope as list and task queries."""
    item: ApprovalRequest | None = await db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == request_id,
            approval_scope(user),
        )
    )
    return item


async def _failure(db, exc: ApprovalError | CostingError | GovernanceError):
    await db.rollback()
    if isinstance(exc, ApprovalError):
        return error(str(exc), exc.status_code)
    return error(exc.code, exc.status_code, data={"error_code": exc.code})


@router.get("/catalog")
async def approval_catalog(current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Any:
    """List executable application types, scoped templates, fields and eligible Key targets."""
    return success(data=await ApprovalService.catalog(db, current_user))


@router.post("/requests/{request_id}/funding")
async def request_funding(
    request_id: int, body: FundingRequest, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Any:
    """Ask finance or the owning project manager to fund a pending department decision."""
    item = await _request(db, request_id, current_user)
    if item is None:
        return error("APPROVAL_NOT_FOUND", 404)
    try:
        child = await ApprovalService.fund(db, request=item, user=current_user, expected_version=body.expected_version)
    except (ApprovalError, GovernanceError, CostingError) as exc:
        return await _failure(db, exc)
    return success(data=public_request(child, current_user), message_key="COMMON_SUBMITTED")


@router.get("/templates")
async def list_templates(
    biz_type: str = Query(""),
    keyword: str = Query(""),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """查询当前用户可见的审批模板。

    业务用途：给审批配置页返回未删除模板，支持按业务类型与关键字过滤。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.list_templates`；数据范围另受 `_template_scope` 约束。
    本接口不分页，也不写 AuditService 审计日志。

    Args:
        biz_type: 业务类型精确匹配，默认空字符串表示不过滤。
        keyword: 模糊匹配 name/code/description，默认空字符串表示不过滤。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        统一成功响应，`data` 为模板字典列表。
    """
    conditions = [
        ApprovalTemplate.deleted_at.is_(None),
        ApprovalTemplate.biz_type.not_in(tuple(BUILTINS)),
        *_template_scope(current_user),
    ]
    if biz_type:
        conditions.append(ApprovalTemplate.biz_type == biz_type)
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        conditions.append(
            or_(
                ApprovalTemplate.name.ilike(pattern),
                ApprovalTemplate.code.ilike(pattern),
                ApprovalTemplate.description.ilike(pattern),
            )
        )
    rows = (
        (await db.execute(select(ApprovalTemplate).where(*conditions).order_by(ApprovalTemplate.created_at.desc())))
        .scalars()
        .unique()
        .all()
    )
    return success(data=[item.to_dict() for item in rows])


@router.get("/templates/{template_id}")
async def get_template(template_id: int, current_user=Depends(get_current_user), db=Depends(get_db)) -> Any:
    """获取单条审批模板详情。

    业务用途：按 ID 读取模板配置。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_template`；不可见或已删除时返回 404。
    本接口不写 AuditService 审计日志。

    Args:
        template_id: 模板 ID。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        成功时返回模板字典；找不到时返回 `APPROVAL_TEMPLATE_NOT_FOUND`。
    """
    item = await _template(db, template_id, current_user)
    return success(data=item.to_dict()) if item else error("APPROVAL_TEMPLATE_NOT_FOUND", 404)


@router.post("/templates")
async def create_template(
    body: TemplateCreate,
    current_user=Depends(require_admin_or_enterprise_owner),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """创建审批模板。

    业务用途：管理员或企业主新增模板及步骤定义。
    鉴权方式：Bearer JWT + `require_admin_or_enterprise_owner`。
    所需权限：`function.create_template`，且角色须为 admin 或 enterprise_owner。
    审计日志：本路由不写 AuditService；模板编码唯一性与范围规则由 ApprovalService 校验。

    Args:
        body: 模板创建体，含名称、编码、业务类型与步骤。
        current_user: 当前管理员或企业主。
        db: 异步数据库会话。

    Returns:
        成功时返回新模板字典；业务校验失败返回 400。
    """
    await require_components(db, ("workflow.approval_templates",))
    try:
        item = await ApprovalService.create_template(db, owner=current_user, body=body)
    except (ApprovalError, GovernanceError, CostingError) as exc:
        return await _failure(db, exc)
    return success(data=item.to_dict(), message_key="COMMON_CREATED")


@router.put("/templates/{template_id}")
async def update_template(
    template_id: int,
    body: TemplateUpdate,
    current_user=Depends(require_admin_or_enterprise_owner),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """更新审批模板字段。

    业务用途：修改已有模板的可变字段。
    鉴权方式：Bearer JWT + `require_admin_or_enterprise_owner`。
    所需权限：`function.update_template`，且须落入 `_template_manage_scope`。
    审计日志：本路由不写 AuditService。

    Args:
        template_id: 模板 ID。
        body: 部分更新字段。
        current_user: 当前管理员或企业主。
        db: 异步数据库会话。

    Returns:
        成功时返回更新后的模板字典；越权或已删除返回 404。
    """
    await require_components(db, ("workflow.approval_templates",))
    item = await db.scalar(
        select(ApprovalTemplate).where(
            ApprovalTemplate.id == template_id,
            ApprovalTemplate.deleted_at.is_(None),
            ApprovalTemplate.biz_type.not_in(tuple(BUILTINS)),
            *_template_manage_scope(current_user),
        )
    )
    if not item:
        return error("APPROVAL_TEMPLATE_NOT_FOUND", 404)
    await ApprovalService.update_template(db, item, body.model_dump(exclude_unset=True))
    return success(data=item.to_dict(), message_key="COMMON_UPDATED")


@router.put("/templates/{template_id}/toggle")
async def toggle_template(
    template_id: int,
    body: TemplateToggleActive,
    current_user=Depends(require_admin_or_enterprise_owner),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """启停指定审批模板。

    业务用途：按模板 ID 切换 `is_active`，不影响已提交申请。
    鉴权方式：Bearer JWT + `require_admin_or_enterprise_owner`。
    所需权限：`function.toggle_template`，且须落入 `_template_manage_scope`。
    审计日志：本路由不写 AuditService。

    Args:
        template_id: 模板 ID。
        body: 目标启停状态。
        current_user: 当前管理员或企业主。
        db: 异步数据库会话。

    Returns:
        成功时返回 `{id, is_active}`；找不到模板返回 404。
    """
    if body.is_active:
        await require_components(db, ("workflow.approval_templates",))
    item = await db.scalar(
        select(ApprovalTemplate).where(
            ApprovalTemplate.id == template_id,
            ApprovalTemplate.deleted_at.is_(None),
            ApprovalTemplate.biz_type.not_in(tuple(BUILTINS)),
            *_template_manage_scope(current_user),
        )
    )
    if not item:
        return error("APPROVAL_TEMPLATE_NOT_FOUND", 404)
    await ApprovalService.update_template(db, item, {"is_active": body.is_active})
    return success(data={"id": item.id, "is_active": item.is_active})


@router.delete("/templates/{template_id}")
async def delete_template(
    template_id: int,
    current_user=Depends(require_admin_or_enterprise_owner),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """软删除审批模板。

    业务用途：将模板标记 `deleted_at` 并停用，不物理删除历史申请。
    鉴权方式：Bearer JWT + `require_admin_or_enterprise_owner`。
    所需权限：`function.delete_template`，且须落入 `_template_manage_scope`。
    审计日志：本路由不写 AuditService。

    Args:
        template_id: 模板 ID。
        current_user: 当前管理员或企业主。
        db: 异步数据库会话。

    Returns:
        成功响应；找不到模板返回 404。
    """
    item = await db.scalar(
        select(ApprovalTemplate).where(
            ApprovalTemplate.id == template_id,
            ApprovalTemplate.deleted_at.is_(None),
            ApprovalTemplate.biz_type.not_in(tuple(BUILTINS)),
            *_template_manage_scope(current_user),
        )
    )
    if not item:
        return error("APPROVAL_TEMPLATE_NOT_FOUND", 404)
    await ApprovalService.delete_template(db, item)
    return success(message_key="COMMON_DELETED")


@router.get("/requests")
async def list_requests(
    status: str = Query(""),
    biz_type: str = Query(""),
    keyword: str = Query(""),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """查询审批申请列表。

    业务用途：按角色返回可见申请，并可按状态、业务类型和关键字过滤。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.list_requests`。
    查询范围：管理员看全部；企业主看本企业；其他角色只看自己提交的申请。
    本接口不分页，也不写 AuditService 审计日志。

    Args:
        status: 申请状态精确匹配，默认空字符串表示不过滤。
        biz_type: 业务类型精确匹配，默认空字符串表示不过滤。
        keyword: 模糊匹配 title/description/biz_type，默认空字符串表示不过滤。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        统一成功响应，`data` 为申请字典列表。
    """
    conditions = [approval_scope(current_user)]
    if status:
        conditions.append(ApprovalRequest.status == status)
    if biz_type:
        conditions.append(ApprovalRequest.biz_type == biz_type)
    if keyword.strip():
        pattern = f"%{keyword.strip()}%"
        conditions.append(
            or_(
                ApprovalRequest.title.ilike(pattern),
                ApprovalRequest.description.ilike(pattern),
                ApprovalRequest.biz_type.ilike(pattern),
            )
        )
    rows = (
        (
            await db.execute(
                select(ApprovalRequest)
                .where(*conditions)
                .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
            )
        )
        .scalars()
        .unique()
        .all()
    )
    return success(data=[public_request(item, current_user) for item in rows])


@router.get("/requests/{request_id}")
async def get_request(request_id: int, current_user=Depends(get_current_user), db=Depends(get_db)) -> Any:
    """获取单条审批申请详情。

    业务用途：按 ID 读取申请及当前状态。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_request`；非管理员仅能看本企业申请。
    本接口不写 AuditService 审计日志。

    Args:
        request_id: 申请 ID。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        成功时返回申请字典；找不到返回 `APPROVAL_NOT_FOUND`。
    """
    item = await _request(db, request_id, current_user)
    return success(data=public_request(item, current_user)) if item else error("APPROVAL_NOT_FOUND", 404)


@router.post("/requests")
async def create_request(
    body: ApprovalRequestCreate,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """提交新的审批申请。

    业务用途：按启用中的模板创建待审批单据。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.create_request`。
    审计日志：本路由不写 AuditService。

    Args:
        body: 申请创建体，含标题、业务类型与业务明细。
        current_user: 申请人。
        db: 异步数据库会话。

    Returns:
        成功时返回新申请字典；模板不可用等业务错误返回 400。
    """
    try:
        item = await ApprovalService.create_request(db, applicant=current_user, body=body)
    except (ApprovalError, GovernanceError, CostingError) as exc:
        return await _failure(db, exc)
    return success(data=public_request(item, current_user), message_key="COMMON_SUBMITTED")


async def _act(request_id, body, http_request, current_user, db, action):
    """执行通过或驳回，并记录审批人客户端信息。

    申请必须仍为 pending，且当前用户须是本步骤审批人。
    通过且没有后续步骤时，ApprovalService 会执行对应业务动作。
    操作者 IP/UA 写入 ApprovalRecord，不写 AuditService。

    Args:
        request_id: 申请 ID。
        body: 审批意见。
        http_request: FastAPI Request，用于取客户端 IP 与 User-Agent。
        current_user: 审批人。
        db: 异步数据库会话。
        action: `approved` 或 `rejected`。

    Returns:
        成功时返回更新后的申请字典；不存在或状态不允许时返回错误响应。
    """
    item = await _request(db, request_id, current_user)
    if not item:
        return error("APPROVAL_NOT_FOUND", 404)
    try:
        item = await ApprovalService.act(
            db,
            request=item,
            approver=current_user,
            action=action,
            comment=body.comment,
            decision_id=body.decision_id,
            expected_step=body.expected_step,
            expected_version=body.expected_version,
            operator_ip=http_request.client.host if http_request.client else None,
            operator_ua=http_request.headers.get("user-agent"),
        )
    except (ApprovalError, GovernanceError, CostingError) as exc:
        return await _failure(db, exc)
    value = public_request(item, current_user)
    value["decision"] = workflow_state(item)["decisions"][body.decision_id]["result"]
    return success(data=value)


@router.put("/requests/{request_id}/approve")
async def approve_request(
    request_id: int,
    body: ApprovalAction,
    request: Request,
    current_user=Depends(get_current_user),
    db=Depends(get_db),
) -> Any:
    """通过当前步骤的审批申请。

    业务用途：当前步骤审批人同意申请；最后一步通过后触发业务落地。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.approve_request`，且须匹配当前步骤审批人规则。
    审计日志：不写 AuditService；动作码落在 ApprovalRecord.action=`approved`。

    Args:
        request_id: 申请 ID。
        body: 审批意见。
        request: HTTP 请求，用于记录操作者 IP/UA。
        current_user: 当前审批人。
        db: 异步数据库会话。

    Returns:
        成功时返回更新后的申请字典。
    """
    return await _act(request_id, body, request, current_user, db, "approved")


@router.put("/requests/{request_id}/reject")
async def reject_request(
    request_id: int,
    body: ApprovalAction,
    request: Request,
    current_user=Depends(get_current_user),
    db=Depends(get_db),
) -> Any:
    """驳回当前步骤的审批申请。

    业务用途：当前步骤审批人拒绝申请，流程结束。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.reject_request`，且须匹配当前步骤审批人规则。
    审计日志：不写 AuditService；动作码落在 ApprovalRecord.action=`rejected`。

    Args:
        request_id: 申请 ID。
        body: 驳回意见。
        request: HTTP 请求，用于记录操作者 IP/UA。
        current_user: 当前审批人。
        db: 异步数据库会话。

    Returns:
        成功时返回更新后的申请字典。
    """
    return await _act(request_id, body, request, current_user, db, "rejected")


@router.put("/requests/{request_id}/cancel")
async def cancel_request(request_id: int, current_user=Depends(get_current_user), db=Depends(get_db)) -> Any:
    """撤销待处理的审批申请。

    业务用途：申请人或管理员取消尚未结束的申请。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.cancel_request`；服务层还要求申请人本人或管理员。
    审计日志：本路由不写 AuditService。

    Args:
        request_id: 申请 ID。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        成功时返回取消后的申请字典。
    """
    item = await _request(db, request_id, current_user)
    if not item:
        return error("APPROVAL_NOT_FOUND", 404)
    try:
        item = await ApprovalService.cancel(db, request=item, user=current_user)
    except (ApprovalError, GovernanceError, CostingError) as exc:
        return await _failure(db, exc)
    return success(data=public_request(item, current_user))


@router.get("/tasks/pending")
async def pending_tasks(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    keyword: str = Query(""),
    current_user=Depends(get_current_user),
    db=Depends(get_db),
) -> Any:
    """分页查询当前用户待办审批。

    业务用途：列出当前步骤轮到自己处理的 pending 申请。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.pending_tasks`。
    本接口不写 AuditService 审计日志。

    Args:
        page: 页码，从 1 开始，默认 1。
        per_page: 每页条数，默认 20，上限 100。
        keyword: 按标题或业务类型过滤，默认空字符串表示不过滤。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        成功响应，`data` 含当前页申请列表与总条数。
    """
    return success(
        data=await ApprovalService.pending_tasks(db, user=current_user, page=page, per_page=per_page, keyword=keyword)
    )


@router.get("/tasks/my")
async def my_tasks(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    keyword: str = Query("", max_length=256),
    status: str = Query("", pattern="^(pending|approved|rejected|cancelled)?$"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Count and page only applications submitted by the signed-in user."""
    return success(
        data=await ApprovalService.pending_tasks(
            db,
            user=current_user,
            page=page,
            per_page=per_page,
            keyword=keyword,
            status=status,
            view="mine",
        )
    )


@router.get("/workflows/status")
async def workflow_status(current_user=Depends(get_current_user), db=Depends(get_db)) -> Any:
    """查询可管理模板的启停状态。

    业务用途：按模板编码返回 `is_active`，供工作流开关页使用。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.workflow_status`；数据范围使用 `_template_manage_scope`。
    本接口不写 AuditService 审计日志。

    Args:
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        成功响应，`data` 为 `{template_code: is_active}`。
    """
    rows = (
        (
            await db.execute(
                select(ApprovalTemplate).where(
                    ApprovalTemplate.deleted_at.is_(None),
                    ApprovalTemplate.biz_type.not_in(tuple(BUILTINS)),
                    *_template_manage_scope(current_user),
                )
            )
        )
        .scalars()
        .all()
    )
    return success(data={item.code: item.is_active for item in rows})


@router.put("/workflows/{code}/toggle")
async def toggle_workflow(
    code: str,
    body: TemplateToggleActive,
    current_user=Depends(require_admin_or_enterprise_owner),
    db=Depends(get_db),
) -> Any:
    """按模板编码启停审批工作流。

    业务用途：前端用业务编码而不是数字 ID 切换模板状态。
    鉴权方式：Bearer JWT + `require_admin_or_enterprise_owner`。
    所需权限：`function.toggle_workflow`，且须落入 `_template_manage_scope`。
    审计日志：本路由不写 AuditService。

    Args:
        code: 模板编码。
        body: 目标启停状态。
        current_user: 当前管理员或企业主。
        db: 异步数据库会话。

    Returns:
        成功时返回 `{code, is_active}`；找不到模板返回 404。
    """
    if body.is_active:
        await require_components(db, ("workflow.approval_templates",))
    item = await db.scalar(
        select(ApprovalTemplate).where(
            ApprovalTemplate.code == code,
            ApprovalTemplate.deleted_at.is_(None),
            ApprovalTemplate.biz_type.not_in(tuple(BUILTINS)),
            *_template_manage_scope(current_user),
        )
    )
    if not item:
        return error("APPROVAL_TEMPLATE_NOT_FOUND", 404)
    await ApprovalService.update_template(db, item, {"is_active": body.is_active})
    return success(data={"code": code, "is_active": item.is_active})
