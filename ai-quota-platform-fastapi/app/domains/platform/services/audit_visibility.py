"""Shared actor, tenant and time boundaries for hot and archived audit reads."""

from sqlalchemy import false, select

from app.domains.platform.models.user import User
from app.utils.time_utils import db_datetime


def audit_conditions(
    model,
    user,
    user_id: int | None = None,
    action: str = "",
    resource_type: str = "",
    is_privileged: bool | None = None,
    enterprise_id: int | None = None,
    start_date=None,
    end_date=None,
) -> list:
    """Narrow the authenticated scope. A query parameter can never widen it."""
    conditions = []
    if not user.is_admin():
        if user.enterprise_id is None:
            return [false()]
        conditions.append(model.enterprise_id == user.enterprise_id)
        if user.is_employee():
            conditions.append(model.user_id == user.id)
        elif user.is_department_admin():
            if user.department_id is None:
                return [false()]
            conditions.append(
                model.user_id.in_(
                    select(User.id).where(
                        User.department_id == user.department_id, User.enterprise_id == user.enterprise_id
                    )
                )
            )
    if enterprise_id is not None:
        conditions.append(model.enterprise_id == enterprise_id)
    if user_id is not None:
        conditions.append(model.user_id == user_id)
    if action:
        conditions.append(model.action == action)
    if resource_type:
        conditions.append(model.resource_type == resource_type)
    if is_privileged is not None:
        conditions.append(model.is_privileged.is_(is_privileged))
    if start_date is not None:
        conditions.append(model.created_at >= db_datetime(start_date))
    if end_date is not None:
        conditions.append(model.created_at <= db_datetime(end_date))
    return conditions
