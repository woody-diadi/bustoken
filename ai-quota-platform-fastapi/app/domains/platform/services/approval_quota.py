"""Department-owned Key requests and linked finance or project funding decisions."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.domains.governance.contracts import (
    GovernancePrincipal,
    OperationReasonScene,
    QuotaTransactionActorType,
    QuotaTransactionEventCode,
    quantize_quota_eq,
)
from app.domains.governance.key_lifecycle import AccessKeyLifecycleService
from app.domains.governance.ledger import QuotaLedgerService
from app.domains.governance.models import (
    AccessKey,
    Project,
    ProjectDepartmentAllocation,
    QuotaAccount,
    QuotaBalanceProjection,
)
from app.domains.governance.operation_reason_service import OperationReasonService
from app.domains.governance.repository import SqlAlchemyGovernanceRepository
from app.domains.platform.models.approval_request import ApprovalRequest
from app.domains.platform.models.user import User
from app.domains.platform.services.approval_policy import (
    DEPARTMENT,
    EMPLOYEE,
    PROJECT,
    ApprovalError,
    can_submit,
    workflow_state,
)
from app.utils.time_utils import utc_naive_now


CLIENT_TYPES = ("openai_chat", "openai_responses", "anthropic_messages")


def positive_id(value: Any, name: str) -> int:
    if type(value) is not int or not 0 < value < 2**63:
        raise ApprovalError(f"{name} 必须为正整数")
    return value


def amount(value: Any) -> Decimal:
    try:
        parsed = Decimal(str(value))
        checked = quantize_quota_eq(parsed, allow_zero=False)
        if checked != parsed or checked >= 10**16:
            raise ValueError
        return checked
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ApprovalError("请输入大于零且小数位不超过 12 位的额度") from exc


async def employee_targets(db: AsyncSession, user: User) -> list[dict[str, Any]]:
    """Only disclose a label and identifier, never the department or project balance."""
    if not can_submit(user, EMPLOYEE):
        return []
    owner = user.enterprise_id
    now = utc_naive_now()
    source = QuotaAccount
    allocation = ProjectDepartmentAllocation
    targets = (
        await db.execute(
            select(source, Project.name)
            .outerjoin(
                allocation,
                and_(allocation.id == source.project_department_allocation_id, allocation.enterprise_id == owner),
            )
            .outerjoin(Project, and_(Project.id == allocation.project_id, Project.enterprise_id == owner))
            .where(
                source.enterprise_id == owner,
                source.status == "active",
                or_(
                    and_(source.scope_type == "department", source.department_id == user.department_id),
                    and_(
                        source.scope_type == "project_department",
                        allocation.department_id == user.department_id,
                        allocation.status == "active",
                        allocation.valid_from <= now,
                        or_(allocation.valid_until.is_(None), allocation.valid_until > now),
                        Project.lifecycle == "active",
                        or_(Project.start_at.is_(None), Project.start_at <= now),
                        or_(Project.end_at.is_(None), Project.end_at > now),
                    ),
                ),
            )
            .order_by(source.id)
        )
    ).all()
    output = [
        {"source_quota_account_id": account.id, "label": project or account.name, "access_key_id": None}
        for account, project in targets
    ]
    parents = {item["source_quota_account_id"]: item["label"] for item in output}
    wallet = aliased(QuotaAccount)
    keys = (
        await db.execute(
            select(AccessKey, wallet.parent_quota_account_id)
            .join(wallet, and_(wallet.access_key_id == AccessKey.id, wallet.enterprise_id == owner))
            .where(
                AccessKey.enterprise_id == owner,
                AccessKey.owner_user_id == user.id,
                AccessKey.status == "active",
                or_(AccessKey.expires_at.is_(None), AccessKey.expires_at > now),
                wallet.status == "active",
                wallet.parent_quota_account_id.in_(parents.keys()),
            )
            .order_by(AccessKey.id)
        )
    ).all()
    return [
        {"source_quota_account_id": parent, "label": f"{parents[parent]} / {key.name}", "access_key_id": key.id}
        for key, parent in keys
    ] + output


async def employee_detail(
    db: AsyncSession,
    employee: User,
    data: dict[str, Any],
    *,
    manager: User | None = None,
) -> dict[str, Any]:
    """Rebuild the target from authoritative rows on both submission and approval."""
    owner = employee.enterprise_id
    dept_id = employee.department_id
    if not owner or not dept_id or not can_submit(employee, EMPLOYEE):
        raise ApprovalError("申请人没有有效的所属部门", 403)
    repo = SqlAlchemyGovernanceRepository(db)
    source_id = positive_id(data.get("source_quota_account_id"), "source_quota_account_id")
    source = await repo.account(owner, source_id, lock=True)
    dept = await repo.department(owner, dept_id, lock=True)
    if not source or not dept or dept.status != "active" or source.status != "active":
        raise ApprovalError("申请的部门或来源账户不可用", 409)
    if manager and (
        manager.role != "department_admin"
        or manager.enterprise_id != owner
        or manager.department_id != dept_id
        or dept.admin_user_id not in (None, manager.id)
    ):
        raise ApprovalError("仅所属部门的现任负责人可以分配额度", 403)
    now = await repo.database_time()
    project_id = None
    allocation_id = source.project_department_allocation_id
    if source.scope_type == "project_department" and allocation_id:
        alloc = await repo.allocation(owner, allocation_id, lock=True)
        if alloc is None or alloc.department_id != dept_id or alloc.status != "active":
            raise ApprovalError("项目未向该部门分配额度", 403)
        project_id = alloc.project_id
        project = await repo.project(owner, project_id, lock=True)
        if (
            not project
            or project.lifecycle != "active"
            or (project.start_at is not None and now < project.start_at)
            or (project.end_at is not None and now >= project.end_at)
            or now < alloc.valid_from
            or (alloc.valid_until is not None and now >= alloc.valid_until)
        ):
            raise ApprovalError("项目或部门分配已不在有效期内", 409)
    elif source.scope_type != "department" or source.department_id != dept_id:
        raise ApprovalError("仅可使用本部门的额度来源", 403)
    scope = "project" if project_id else "department"
    details = {
        "department_id": dept_id,
        "project_id": project_id,
        "project_department_allocation_id": allocation_id,
        "source_quota_account_id": source_id,
        "amount_quota_eq": format(amount(data.get("amount_quota_eq")), "f"),
    }
    if data.get("access_key_id") is None:
        name = data.get("key_name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 128:
            raise ApprovalError("申请新 Key 时请填写名称")
        clients = data.get("allowed_client_types")
        if not isinstance(clients, list) or not clients or any(c not in CLIENT_TYPES for c in clients):
            raise ApprovalError("申请新 Key 时请选择协议")
        return {**details, "key_name": name.strip(), "allowed_client_types": list(dict.fromkeys(clients))}
    key_id = positive_id(data["access_key_id"], "access_key_id")
    key = await repo.key(owner, key_id, lock=True)
    wallet = await db.scalar(
        select(QuotaAccount)
        .where(
            QuotaAccount.enterprise_id == owner,
            QuotaAccount.access_key_id == key_id,
            QuotaAccount.scope_type == "access_key",
            QuotaAccount.status == "active",
            QuotaAccount.parent_quota_account_id == source_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        not key
        or not wallet
        or key.status != "active"
        or key.owner_user_id != employee.id
        or key.scope_type != scope
        or key.project_id != project_id
        or key.department_id != (None if project_id else dept_id)
        or key.project_department_allocation_id != allocation_id
        or (key.expires_at is not None and now >= key.expires_at)
    ):
        raise ApprovalError("只能为本人名下、来源匹配且有效的 Key 申请额度", 403)
    return {**details, "access_key_id": key.id, "key_name": key.name, "quota_account_id": wallet.id}


async def shortfall(db: AsyncSession, owner: int, detail: dict) -> Decimal:
    projected = await db.scalar(
        select(QuotaBalanceProjection.available_quota_eq)
        .where(
            QuotaBalanceProjection.enterprise_id == owner,
            QuotaBalanceProjection.quota_account_id == detail["source_quota_account_id"],
        )
        .with_for_update()
    )
    return max(Decimal(0), amount(detail["amount_quota_eq"]) - (projected or Decimal(0)))


async def check_employee_request(db: AsyncSession, request: ApprovalRequest, manager: User) -> dict:
    detail = request.biz_detail or {}
    employee = await db.scalar(
        select(User)
        .where(
            User.id == request.applicant_id,
            User.enterprise_id == request.enterprise_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not employee or employee.department_id != detail.get("department_id"):
        raise ApprovalError("申请人已离职或变更部门，请撤回后重新申请", 409)
    resolved = await employee_detail(db, employee, detail, manager=manager)
    if any(value != detail.get(key) for key, value in resolved.items()):
        raise ApprovalError("申请目标已变更，请撤回后重新申请", 409)
    return resolved


async def funding_details(db: AsyncSession, original: ApprovalRequest, manager: User) -> tuple[str, dict]:
    if original.biz_type != EMPLOYEE or original.status != "pending":
        raise ApprovalError("仅待审批的员工额度申请可以发起补额", 409)
    detail = await check_employee_request(db, original, manager)
    if not manager.enterprise_id:
        raise ApprovalError("部门负责人必须属于当前企业", 403)
    gap = await shortfall(db, manager.enterprise_id, detail)
    if not gap:
        raise ApprovalError("部门余额已充足，请直接审批员工原单", 409)
    source = await db.scalar(
        select(QuotaAccount)
        .where(
            QuotaAccount.id == detail["source_quota_account_id"],
            QuotaAccount.enterprise_id == manager.enterprise_id,
        )
        .with_for_update()
    )
    if source is None or source.parent_quota_account_id is None:
        raise ApprovalError("缺少所属部门的补额来源", 409)
    project_id = detail["project_id"]
    parent = await db.scalar(
        select(QuotaAccount)
        .where(
            QuotaAccount.id == source.parent_quota_account_id,
            QuotaAccount.enterprise_id == manager.enterprise_id,
            QuotaAccount.scope_type == ("project" if project_id else "enterprise"),
            QuotaAccount.project_id == project_id,
            QuotaAccount.status == "active",
        )
        .with_for_update()
    )
    if parent is None:
        raise ApprovalError("资金来源已停用或不属于当前部门", 409)
    return PROJECT if project_id else DEPARTMENT, {
        "original_request_id": original.id,
        "source_quota_account_id": parent.id,
        "quota_account_id": source.id,
        "department_id": detail["department_id"],
        "project_id": project_id,
        "amount_quota_eq": format(gap, "f"),
    }


async def execute_allocation(
    db: AsyncSession,
    request: ApprovalRequest,
    approver: User,
    original: ApprovalRequest | None,
) -> None:
    owner = request.enterprise_id
    if owner is None:
        raise ApprovalError("缺少申请所属企业")
    repo = SqlAlchemyGovernanceRepository(db)
    if request.biz_type == EMPLOYEE:
        detail = await check_employee_request(db, request, approver)
        if workflow_state(request).get("funding_status") == "pending":
            raise ApprovalError("补额单正在审批，请在到账后确认原单", 409)
        if await shortfall(db, owner, detail):
            raise ApprovalError("部门余额不足，请发起补额，员工原单将保留", 409)
        if "access_key_id" not in detail:
            issuance = await AccessKeyLifecycleService(repo).issue(
                principal=GovernancePrincipal(owner, approver.id, approver.role, approver.department_id),
                owner_user_id=request.applicant_id,
                name=detail["key_name"],
                scope_type="project" if detail["project_id"] else "department",
                department_id=None if detail["project_id"] else detail["department_id"],
                project_id=detail["project_id"],
                project_department_allocation_id=detail["project_department_allocation_id"],
                source_quota_account_id=detail["source_quota_account_id"],
                allocated_quota_eq=detail["amount_quota_eq"],
                allowed_client_types=detail["allowed_client_types"],
                request_policy=None,
                claim_expires_at=None,
                expires_at=None,
                idempotency_key=f"approval:employee-issuance:{request.id}",
            )
            request.biz_detail = {**(request.biz_detail or {}), "issuance_id": issuance.id}
            return
    else:
        if original is None or workflow_state(original).get("funding_request_id") != request.id:
            raise ApprovalError("补额单已失效", 409)
        manager = await db.scalar(
            select(User)
            .where(
                User.id == request.applicant_id,
                User.enterprise_id == owner,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not manager:
            raise ApprovalError("申请补额的部门主已离任", 409)
        kind, detail = await funding_details(db, original, manager)
        if kind != request.biz_type or any(value != (request.biz_detail or {}).get(k) for k, value in detail.items()):
            raise ApprovalError("实际缺口或资金来源已变化，请驳回补额单后由部门主重新确认", 409)
        if kind == PROJECT:
            project = await repo.project(owner, detail["project_id"], lock=True)
            if project is None or project.project_manager_id != approver.id or approver.role != "project_manager":
                raise ApprovalError("只有该项目的项目主可给部门分配项目额度", 403)
        elif approver.role != "finance_admin":
            raise ApprovalError("只有财务可以审批部门补额", 403)
    project_transfer = request.biz_type == PROJECT
    scene = (
        OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION
        if project_transfer
        else OperationReasonScene.QUOTA_ALLOCATION
    )
    options = await repo.operation_reason_options(owner, scene)
    default = next((option for option in options if option.is_default), None)
    if not default:
        raise ApprovalError("请先启用对应分配场景的默认操作原因")
    reason = await OperationReasonService(repo).resolve_active_reason(owner, scene, default.code, request.title)
    await QuotaLedgerService(repo).post_transaction(
        enterprise_id=owner,
        transaction_type="allocation",
        event_code=(
            QuotaTransactionEventCode.PROJECT_DEPARTMENT_ALLOCATION
            if project_transfer
            else QuotaTransactionEventCode.OPERATOR_QUOTA_ALLOCATION
        ),
        source_quota_account_id=detail["source_quota_account_id"],
        target_quota_account_id=detail["quota_account_id"],
        quota_eq_amount=detail["amount_quota_eq"],
        idempotency_key=f"approval:allocation:{request.id}",
        operator_user_id=approver.id,
        actor_type=QuotaTransactionActorType.APPROVAL,
        approved_by_user_id=approver.id,
        approved_at=utc_naive_now(),
        operation_reason=reason,
        note=reason.note,
    )
