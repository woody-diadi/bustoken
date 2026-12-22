"""Usage-record visibility shared by accounting lists and analytics aggregates."""

# 模块说明：实现 usage_visibility 的职责、边界和可观察行为。

# 装配 Any 依赖，使 usage_visibility 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import case, or_, select

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Project


# 业务意图：Preserve enterprise, employee, department and project-manager restrictions.
def visible_usage_conditions(user: Any, owner: int | None, model: Any = UsageRecord) -> list[Any]:
    """Preserve enterprise, employee, department and project-manager restrictions."""
    # 准备 conditions，作为当前流程的中间状态或输出数据。
    conditions: list[Any] = []
    # 根据 owner is not None 选择对应业务分支。
    if owner is not None:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(model.enterprise_id == owner)
    # 调用 getattr 获取 role，供后续业务分支继续处理。
    role = getattr(user, "role", None)
    # 根据 role == 'employee' 选择对应业务分支。
    if role == "employee":
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(model.user_id == user.id)
    # 根据 role == 'department_admin' 选择对应业务分支。
    elif role == "department_admin":
        # 根据 user.department_id is None 选择对应业务分支。
        if user.department_id is None:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(model.id == -1)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            conditions.append(
                or_(
                    model.department_id == user.department_id,
                    model.user_primary_department_id == user.department_id,
                )
            )
    # 根据 role == 'project_manager' 选择对应业务分支。
    elif role == "project_manager":
        # 调用 append 完成当前阶段的外部交互或状态处理。
        conditions.append(
            model.project_id.in_(
                select(Project.id).where(
                    Project.enterprise_id == owner,
                    Project.project_manager_id == user.id,
                )
            )
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return conditions


def net_usage(value: Any) -> Any:
    """Corrections store unsigned quantities. Reverse once before aggregating."""
    return case((UsageRecord.accounting_kind == "reversal", -value), else_=value)
