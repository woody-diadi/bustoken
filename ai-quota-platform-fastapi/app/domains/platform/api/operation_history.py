"""
操作历史路由模块，提供操作历史查询和对比功能。

本模块实现了两个API端点：
1. GET /api/v1/operation-history - 获取操作历史列表（分页、多条件筛选）
2. GET /api/v1/operation-history/{log_id}/diff - 获取操作对比（JSON Diff）

功能说明：
    - 支持按操作类型、用户ID、时间范围、资源类型等条件筛选
    - 只显示包含注释的操作记录（comment字段不为空）
    - 提供JSON格式的操作前后对比功能
    - 所有操作需要用户认证

依赖：
    - AuditLog: 审计日志模型
    - get_db: 数据库会话依赖
    - get_current_user: 用户认证依赖
"""

# 模块说明：实现 operation_history 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 operation_history 使用标准接口完成其职责
# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user
from app.core.log_safety import redact_value

# 复用共享边界 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User
from app.domains.platform.services.audit_visibility import audit_conditions


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/operation-history", tags=["操作历史"])


# 业务意图：获取操作历史（分页、多条件筛选）。
@router.get("")
async def get_operation_history(
    page: int = Query(1, ge=1, description="页码"),
    per_page: int = Query(20, ge=1, le=100, description="每页数量"),
    action: str | None = Query(None, description="操作类型筛选"),
    user_id: int | None = Query(None, description="用户ID筛选"),
    enterprise_id: int | None = Query(None, gt=0, description="企业ID筛选"),
    start_date: AwareDatetime | None = Query(None, description="开始时间"),
    end_date: AwareDatetime | None = Query(None, description="结束时间"),
    resource_type: str | None = Query(None, description="资源类型筛选"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    获取操作历史（分页、多条件筛选）。

    只返回包含注释的操作记录（comment字段不为空）。
    支持按操作类型、用户ID、时间范围、资源类型等条件筛选。

    Args:
        page: 页码，从1开始
        per_page: 每页数量，1-100
        action: 操作类型筛选（如create、update、delete）
        user_id: 用户ID筛选
        start_date: 开始时间筛选
        end_date: 结束时间筛选
        resource_type: 资源类型筛选
        db: 数据库会话
        current_user: 当前认证用户

    Returns:
        dict: 包含分页数据的字典，结构为：
            - items: 操作历史列表
            - total: 总记录数
            - page: 当前页码
            - per_page: 每页数量
    """
    query = _history(
        current_user,
        enterprise_id=enterprise_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        start_date=start_date,
        end_date=end_date,
    )
    count_query = select(func.count()).select_from(query.subquery())
    # 调用 scalar 获取 total，供后续业务分支继续处理。
    total = (await db.execute(count_query)).scalar()

    # 分页查询
    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    # 调用 limit 获取 query，供后续业务分支继续处理。
    query = query.offset((page - 1) * per_page).limit(per_page)
    # 调用 execute 获取 result，供后续业务分支继续处理。
    result = await db.execute(query)
    # 调用 all 获取 items，供后续业务分支继续处理。
    items = result.scalars().all()

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "items": [
            {
                **item.to_dict(),
                **{field: redact_value(getattr(item, field)) for field in ("detail", "action_detail", "comment")},
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "per_page": per_page,
    }


# 业务意图：获取操作对比（JSON Diff）。
@router.get("/{log_id}/diff")
async def get_operation_diff(
    log_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    获取操作对比（JSON Diff）。

    对比指定日志与同资源前一条日志的差异，返回before、after和diff结果。

    Args:
        log_id: 日志ID
        db: 数据库会话
        current_user: 当前认证用户

    Returns:
        dict: 包含对比结果的字典，结构为：
            - before: 操作前的数据
            - after: 操作后的数据
            - diff: 差异结果

    Raises:
        HTTPException: 当日志不存在时返回404错误
    """
    # 查询当前日志
    current = await db.scalar(_history(current_user).where(AuditLog.id == log_id))
    if current is None:
        raise HTTPException(status_code=404, detail="AUDIT_LOG_NOT_FOUND")
    if not current.resource_type or current.resource_id is None or current.resource_id == "":
        return {"comparable": False}
    # Resolve only the immediate prior record. Do not substitute an older record for a hidden change.
    previous_id = (
        select(AuditLog.id)
        .where(
            AuditLog.enterprise_id == current.enterprise_id,
            AuditLog.resource_type == current.resource_type,
            AuditLog.resource_id == current.resource_id,
            AuditLog.id < current.id,
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
        .correlate(None)
        .scalar_subquery()
    )
    previous = await db.scalar(_history(current_user).where(AuditLog.id == previous_id))
    if previous is None:
        return {"comparable": False}
    before, after = redact_value(previous.detail), redact_value(current.detail)
    return {"comparable": True, "before": before, "after": after, "diff": _changes(before, after)}


def _history(user: User, **filters):
    """Apply the same visibility and non-empty comment restrictions to both sides of a comparison."""
    return select(AuditLog).where(
        *audit_conditions(AuditLog, user, **filters), func.length(func.trim(AuditLog.comment)) > 0
    )


def _changes(before: object, after: object, path: tuple[str, ...] = ()) -> list[dict]:
    """Diff sanitized JSON with explicit addition/removal semantics, including nulls."""
    if isinstance(before, dict) and isinstance(after, dict):
        result = []
        for name in sorted(before.keys() | after.keys()):
            location = (*path, name)
            if name not in before:
                result.append({"path": location, "op": "add", "after": after[name]})
            elif name not in after:
                result.append({"path": location, "op": "remove", "before": before[name]})
            else:
                result.extend(_changes(before[name], after[name], location))
        return result
    if type(before) is type(after) and before == after:
        return []
    return [{"path": path, "op": "replace", "before": before, "after": after}]


__all__ = ["router"]
