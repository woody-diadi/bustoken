"""Resource-scoped approval rights shared by queries, workflow decisions and responses."""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, false, or_, select, true

from app.domains.governance.models import Department, Project
from app.domains.platform.models.approval_record import ApprovalRecord
from app.domains.platform.models.approval_request import ApprovalRequest as Request
from app.domains.platform.models.approval_template import ApprovalTemplateStep as Step
from app.domains.platform.models.user import User


FINANCE_ROLES = frozenset({"enterprise_owner", "finance_admin"})
COST_ROLES = FINANCE_ROLES | {"operations_admin"}
CONFIGURABLE = {
    "quota_change": ("quota_account_id", "amount_quota_eq"),
    "cost_version_publish": ("provider_account_id", "cost_version_id"),
}
EMPLOYEE = "employee_quota"
DEPARTMENT = "department_funding"
PROJECT = "project_funding"
BUILTINS = {
    EMPLOYEE: ("员工额度申请", "department_admin", "target_department"),
    DEPARTMENT: ("部门补额申请", "role", "finance_admin"),
    PROJECT: ("项目部门补额申请", "role", "project_manager"),
}
RESERVED_PREFIX = "internal_approval_"


class ApprovalError(ValueError):
    """A validation or state conflict safe to return to the operator."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def can_submit(user: User, kind: str) -> bool:
    if not user.enterprise_id:
        return False
    if kind == EMPLOYEE:
        return bool(user.department_id and user.role == "employee")
    if kind == "quota_change":
        return user.role in FINANCE_ROLES
    if kind == "cost_version_publish":
        return user.role in COST_ROLES
    return False


def workflow_state(request: Request) -> dict[str, Any]:
    return dict((request.biz_detail or {}).get("_workflow") or {})


def save_state(request: Request, state: dict[str, Any]) -> None:
    state["version"] = int(state.get("version", 1)) + 1
    request.biz_detail = {**(request.biz_detail or {}), "_workflow": state}


def decision_scope(user: User):
    """Authorize the exact step of a pending request, including its resource."""
    if not user.enterprise_id or user.is_admin():
        return false()
    detail = Request.biz_detail
    dept_id = detail["department_id"].as_integer()
    entitled = []
    if user.role in FINANCE_ROLES:
        entitled.append(
            and_(
                Request.biz_type.in_(tuple(CONFIGURABLE)),
                or_(
                    and_(Step.approver_type == "user", Step.approver_value == str(user.id)),
                    and_(Step.approver_type == "role", Step.approver_value == user.role),
                ),
            )
        )
    if user.role == "finance_admin":
        entitled.append(
            and_(Request.biz_type == DEPARTMENT, Step.approver_type == "role", Step.approver_value == "finance_admin")
        )
    if user.role == "department_admin" and user.department_id:
        entitled.append(
            and_(
                Request.biz_type == EMPLOYEE,
                Step.approver_type == "department_admin",
                Step.approver_value == "target_department",
                dept_id == user.department_id,
                select(Department.id)
                .where(
                    Department.id == user.department_id,
                    Department.enterprise_id == user.enterprise_id,
                    Department.status == "active",
                    or_(Department.admin_user_id.is_(None), Department.admin_user_id == user.id),
                )
                .exists(),
                select(User.id)
                .where(
                    User.id == Request.applicant_id,
                    User.enterprise_id == user.enterprise_id,
                    User.department_id == user.department_id,
                    User.role == "employee",
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .correlate(Request)
                .exists(),
            )
        )
    if user.role == "project_manager":
        entitled.append(
            and_(
                Request.biz_type == PROJECT,
                Step.approver_type == "role",
                Step.approver_value == "project_manager",
                select(Project.id)
                .where(
                    Project.enterprise_id == user.enterprise_id,
                    Project.project_manager_id == user.id,
                    Project.id == detail["project_id"].as_integer(),
                    Project.lifecycle == "active",
                )
                .correlate(Request)
                .exists(),
            )
        )
    if not entitled:
        return false()
    return and_(
        Request.enterprise_id == user.enterprise_id,
        Request.status == "pending",
        Request.applicant_id != user.id,
        select(Step.id)
        .where(
            Step.template_id == Request.template_id,
            Step.step_order == Request.current_step,
            Step.is_parallel.is_(False),
            or_(*entitled),
        )
        .correlate(Request)
        .exists(),
    )


def approval_scope(user: User, view: str = "visible"):
    """Apply the same tenant fence to details, lists, counts and task filters."""
    if view == "pending":
        return decision_scope(user)
    own = Request.applicant_id == user.id
    tenant = Request.enterprise_id == user.enterprise_id if user.enterprise_id else false()
    if view == "mine":
        return and_(true() if user.is_admin() else tenant, own)
    if user.is_admin():
        return true()
    if user.is_enterprise_owner():
        return tenant
    previous = (
        select(ApprovalRecord.id)
        .where(ApprovalRecord.request_id == Request.id, ApprovalRecord.approver_id == user.id)
        .correlate(Request)
        .exists()
    )
    return and_(tenant, or_(own, previous, decision_scope(user)))


def public_request(request: Request, user: User) -> dict[str, Any]:
    value = request.to_dict()
    state = workflow_state(request)
    detail = {key: item for key, item in (request.biz_detail or {}).items() if key != "_workflow"}
    value["biz_detail"] = detail
    value["version"] = int(state.get("version", 1))
    value["funding_status"] = state.get("funding_status")
    value["supported"] = request.biz_type in CONFIGURABLE or request.biz_type in BUILTINS
    if user.is_admin() and user.enterprise_id != request.enterprise_id:
        value.update(description=None, biz_detail={}, records=[], applicant_name=None)
    elif not user.is_admin():
        for record in value["records"]:
            record.pop("operator_ip", None)
            record.pop("operator_ua", None)
        if user.is_enterprise_owner() and request.applicant_id != user.id:
            value["authorization"] = [event["authority"] for event in state.get("decisions", {}).values()]
    if request.biz_type == EMPLOYEE and user.role != "department_admin":
        for key in ("source_quota_account_id", "quota_account_id", "project_department_allocation_id"):
            value["biz_detail"].pop(key, None)
    if request.biz_type in BUILTINS and (user.role == "department_admin" or user.is_enterprise_owner()):
        value["funding_request_id"] = state.get("funding_request_id")
    return value
