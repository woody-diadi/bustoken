"""
用户管理路由模块

提供用户增删改查的 RESTful API 接口，包含用户列表查询、创建用户、
获取用户详情、更新用户信息、删除用户等功能。
所有接口均需要认证授权，不同角色的用户拥有不同的操作权限范围。
"""

# 模块说明：实现 users 的职责、边界和可观察行为。

# 装配 Any 依赖，使 users 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import selectinload

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 用户部门必须属于目标企业，不能只依赖单列外键存在性。
from app.domains.governance.models import Department

# 复用共享边界 app.domains.platform.api.two_factor，避免在本模块复制其规则
from app.domains.platform.api.two_factor import PasswordVerification

# 导入路由复用本模块的人工创建函数，在请求执行时才解析该引用。
from app.domains.platform.api.user_import import router as import_router

# 复用共享边界 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import (
    ROLE_DEPARTMENT_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_FINANCE_ADMIN,
    ROLE_OPERATIONS_ADMIN,
    ROLE_PROJECT_MANAGER,
    User,
)

# 复用共享边界 app.domains.platform.role_policy，避免在本模块复制其规则
from app.domains.platform.role_policy import can_create_role

# 复用共享边界 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import (
    UserCreateRequest,
    UserRateLimitBatchUpdateRequest,
    UserRateLimitUpdateRequest,
    UserUpdateRequest,
)

# 复用共享边界 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import two_factor_service as two_factor

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# API 在 actor/target 用户行锁之前取得部署锁，服务内部调用也保留独立准入。
from app.domains.platform.services.licensing_enforcement import lock_user_admission

# 复用共享边界 app.domains.platform.services.user_service，避免在本模块复制其规则
from app.domains.platform.services.user_service import UserService

# 复用共享边界 app.utils.db_utils，避免在本模块复制其规则
from app.utils.db_utils import escape_like


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["用户管理"])
# 固定导入路径先注册，避免将 import 解析为用户编号。
router.include_router(import_router)


# 业务意图：按上级范围重置 2FA；验证操作者密码，清除绑定、撤销会话并记录审计。
@router.post("/users/{user_id}/2fa/reset")
async def reset_user_two_factor(
    user_id: int,
    body: PasswordVerification,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """按上级范围重置 2FA；验证操作者密码，清除绑定、撤销会话并记录审计。"""
    # 准备 actor_version，作为当前流程的中间状态或输出数据。
    actor_version = current_user.auth_version or 0
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with transactional_session(db):
        # 准备 locked，作为当前流程的中间状态或输出数据。
        locked = {uid: await two_factor.locked_user(db, uid) for uid in sorted({current_user.id, user_id})}
        # 准备 (actor, target)，作为当前流程的中间状态或输出数据。
        actor, target = locked[current_user.id], locked[user_id]
        # 根据 actor_version != (actor.auth_version or 0) or not two_factor.can_reset_two_factor… 选择对应业务分支。
        if actor_version != (actor.auth_version or 0) or not two_factor.can_reset_two_factor(actor, target):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("AUTH_PERMISSION_DENIED", 403)
        # 调用 verification_error 获取 blocked，供后续业务分支继续处理。
        blocked = two_factor.verification_error(actor, password=body.password)
        # 根据 blocked 选择对应业务分支。
        if blocked:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error(blocked, 400)
        # 调用 clear_binding 完成当前阶段的外部交互或状态处理。
        two_factor.clear_binding(target)
        # 调用 audit_change 完成当前阶段的外部交互或状态处理。
        await two_factor.audit_change(db, actor, target, "user.2fa.reset")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"user_id": user_id, "two_factor_enabled": False})


# 业务意图：判断用户是否属于禁止访问用户管理接口的角色。
def _cannot_manage_users(user: User) -> bool:
    """判断用户是否属于禁止访问用户管理接口的角色。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return user.is_employee() or user.is_project_manager() or user.is_finance_admin() or user.is_operations_admin()


# 业务意图：检查当前用户是否有权限管理目标用户。
def _can_manage_user(current, target_user) -> bool:
    """
    检查当前用户是否有权限管理目标用户。

    基于角色层级和企业/部门的归属关系进行判断：
    - 系统管理员可以管理各企业用户
    - 企业主可以管理所属企业下的部门管理员和员工，不能管理其他企业主或系统管理员
    - 部门管理员只能管理同一部门内的员工

    Args:
        current: 当前登录用户对象
        target_user: 目标用户对象

    Returns:
        bool: 有权限返回 True，否则返回 False
    """
    # 根据 current.is_admin() 选择对应业务分支。
    if current.is_admin():
        # The platform administrator must be able to maintain users created
        # under any enterprise, including their gateway limits.
        return True
    # 根据 current.is_enterprise_owner() 选择对应业务分支。
    if current.is_enterprise_owner():
        # 根据 target_user.is_admin() or target_user.is_enterprise_owner() 选择对应业务分支。
        if target_user.is_admin() or target_user.is_enterprise_owner():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bool(current.enterprise_id and current.enterprise_id == target_user.enterprise_id)
    # 根据 current.is_department_admin() 选择对应业务分支。
    if current.is_department_admin():
        # 根据 not target_user.is_employee() 选择对应业务分支。
        if not target_user.is_employee():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bool(
            current.enterprise_id
            and current.enterprise_id == target_user.enterprise_id
            and current.department_id
            and current.department_id == target_user.department_id
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return False


# 业务意图：Apply the shared role creation matrix at the server authorization boundary.
def _can_create_role(current: User, target_role_str: str) -> bool:
    """Apply the shared role creation matrix at the server authorization boundary."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return can_create_role(current.role, target_role_str)


# 业务意图：Load an active custom role that is valid for the target enterprise.
async def _get_assignable_custom_role(
    db: AsyncSession,
    role_id: int,
    enterprise_id: int | None,
) -> Role | None:
    """Load an active custom role that is valid for the target enterprise."""
    # 调用 execute 获取 result，供后续业务分支继续处理。
    result = await db.execute(
        select(Role).where(
            Role.id == role_id,
            Role.is_system.is_(False),
            Role.is_active.is_(True),
            Role.deleted_at.is_(None),
            or_(Role.enterprise_id.is_(None), Role.enterprise_id == enterprise_id),
        )
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result.scalar_one_or_none()


# 业务意图：获取用户列表，支持分页、关键字搜索和角色过滤，默认按用户 ID 升序返回。
@router.get("/users")
async def list_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    keyword: str = Query(""),
    role: str = Query(""),
    enterprise_id: int = Query(None),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    获取用户列表，支持分页、关键字搜索和角色过滤，默认按用户 ID 升序返回。

    不同角色的用户只能看到各自权限范围内的用户数据：
    - 系统管理员：默认只看企业主，但可通过 role 参数显式过滤其他角色（如 department_admin）
    - 企业主可以看到所属企业下的部门管理员和员工
    - 部门管理员只能看到所属部门下的员工
    - 员工无权限访问此接口

    Args:
        page (int): 页码，从1开始，默认1
        per_page (int): 每页条数，默认20
        keyword (str): 搜索关键字，模糊匹配用户名、邮箱和工号，可选
        role (str): 角色过滤，按角色标识精确过滤，可选
        enterprise_id (int): 企业ID过滤，管理员可按企业筛选，可选
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含用户列表、总数、页码和每页条数的成功响应

    Raises:
        403: 员工用户调用时返回权限不足错误
    """
    # 根据 _cannot_manage_users(current_user) 选择对应业务分支。
    if _cannot_manage_users(current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 where 获取 stmt，供后续业务分支继续处理。
    stmt = (
        select(User)
        .options(
            selectinload(User.enterprise_rel),
            selectinload(User.department),
            selectinload(User.custom_role),
        )
        .where(User.deleted_at.is_(None))
    )
    # 根据 current_user.is_admin() 选择对应业务分支。
    if current_user.is_admin():
        # Apply enterprise_id filter if provided
        if enterprise_id:
            # 调用 where 获取 stmt，供后续业务分支继续处理。
            stmt = stmt.where(User.enterprise_id == enterprise_id)
    # 根据 current_user.is_enterprise_owner() 选择对应业务分支。
    elif current_user.is_enterprise_owner():
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(
            User.enterprise_id == current_user.enterprise_id,
            User.role.in_(
                [
                    ROLE_FINANCE_ADMIN,
                    ROLE_OPERATIONS_ADMIN,
                    ROLE_DEPARTMENT_ADMIN,
                    ROLE_PROJECT_MANAGER,
                    ROLE_EMPLOYEE,
                ]
            ),
        )
        # Apply enterprise_id filter if provided (should match current user's enterprise)
        if enterprise_id:
            # 调用 where 获取 stmt，供后续业务分支继续处理。
            stmt = stmt.where(User.enterprise_id == enterprise_id)
    # 根据 current_user.is_department_admin() 选择对应业务分支。
    elif current_user.is_department_admin():
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(
            User.enterprise_id == current_user.enterprise_id,
            User.department_id == current_user.department_id,
            User.role == ROLE_EMPLOYEE,
        )
    # 角色筛选只能收窄已授权的用户集合，企业负责人下拉同样必须尊重它。
    if role:
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(User.role == role)
    # 根据 keyword 选择对应业务分支。
    if keyword:
        # 调用 escape_like 获取 escaped_keyword，供后续业务分支继续处理。
        escaped_keyword = escape_like(keyword)
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(
            or_(
                User.username.like(f"%{escaped_keyword}%"),
                User.email.like(f"%{escaped_keyword}%"),
                User.employee_no.like(f"%{escaped_keyword}%"),
            )
        )
    # 调用 order_by 获取 stmt，供后续业务分支继续处理。
    stmt = stmt.order_by(User.id)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(stmt.offset((page - 1) * per_page).limit(per_page))
    # 调用 all 获取 users，供后续业务分支继续处理。
    users = r.scalars().all()
    # 调用 select 获取 count_stmt，供后续业务分支继续处理。
    count_stmt = select(func.count(User.id))
    # 根据 stmt.whereclause is not None 选择对应业务分支。
    if stmt.whereclause is not None:
        # 调用 where 获取 count_stmt，供后续业务分支继续处理。
        count_stmt = count_stmt.where(stmt.whereclause)
    # 调用 scalar_one 获取 total，供后续业务分支继续处理。
    total = (await db.execute(count_stmt)).scalar_one()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"users": [u.to_dict() for u in users], "total": total, "page": page, "per_page": per_page})


# 业务意图：添加新用户，验证权限、角色和关联关系。
@router.post("/users")
async def add_user(
    body: UserCreateRequest, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Any:
    """
    添加新用户，验证权限、角色和关联关系。

    创建用户时会依次检查：
    - 用户名和邮箱的唯一性
    - 当前用户是否有权创建该角色类型的用户
    - 用户的企业和部门关联关系是否正确
    - 可选的自定义角色是否存在且有效
    操作成功后会记录审计日志。

    Args:
        body (UserCreateRequest): 创建用户请求体，包含用户名、邮箱、密码、角色、企业ID、部门ID、职位、自定义角色ID等信息
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含新创建用户信息的成功响应，message 为"用户添加成功"

    Raises:
        400: 用户名/邮箱已存在、参数校验失败、企业/部门关联缺失
        403: 权限不足，不能创建指定角色的用户
    """
    # 根据 _cannot_manage_users(current_user) 选择对应业务分支。
    if _cannot_manage_users(current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(User).where(User.username == body.username))
    # 根据 r.scalar_one_or_none() 选择对应业务分支。
    if r.scalar_one_or_none():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_EXISTS", 400)
    # 根据 body.email 选择对应业务分支。
    if body.email:
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(User).where(User.email == body.email))
        # 根据 r.scalar_one_or_none() 选择对应业务分支。
        if r.scalar_one_or_none():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("USER_EMAIL_EXISTS", 400)
    # 根据 not _can_create_role(current_user, body.role) 选择对应业务分支。
    if not _can_create_role(current_user, body.role):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_TYPE_CREATE_DENIED", 403)
    # 根据 current_user.is_admin() 选择对应业务分支。
    if current_user.is_admin():
        # 准备 _enterprise_id，作为当前流程的中间状态或输出数据。
        _enterprise_id = body.enterprise_id
        # 准备 _dept_id，作为当前流程的中间状态或输出数据。
        _dept_id = body.department_id
    # 根据 current_user.is_enterprise_owner() 选择对应业务分支。
    elif current_user.is_enterprise_owner():
        # 准备 _enterprise_id，作为当前流程的中间状态或输出数据。
        _enterprise_id = current_user.enterprise_id
        # 准备 _dept_id，作为当前流程的中间状态或输出数据。
        _dept_id = body.department_id
    # 根据 current_user.is_department_admin() 选择对应业务分支。
    elif current_user.is_department_admin():
        # 准备 _enterprise_id，作为当前流程的中间状态或输出数据。
        _enterprise_id = current_user.enterprise_id
        # 准备 _dept_id，作为当前流程的中间状态或输出数据。
        _dept_id = current_user.department_id
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 _enterprise_id，作为当前流程的中间状态或输出数据。
        _enterprise_id = current_user.enterprise_id
        # 准备 _dept_id，作为当前流程的中间状态或输出数据。
        _dept_id = None
    # 根据 not _enterprise_id 选择对应业务分支。
    if not _enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_ENTERPRISE_REQUIRED", 400)
    # 根据 body.role in (ROLE_DEPARTMENT_ADMIN, ROLE_EMPLOYEE) and (not _dept_id) 选择对应业务分支。
    if body.role in (ROLE_DEPARTMENT_ADMIN, ROLE_EMPLOYEE) and not _dept_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_DEPARTMENT_REQUIRED", 400, role=body.role)
    # 根据 body.custom_role_id 选择对应业务分支。
    if body.custom_role_id:
        # 调用 _get_assignable_custom_role 获取 custom_role，供后续业务分支继续处理。
        custom_role = await _get_assignable_custom_role(db, body.custom_role_id, _enterprise_id)
        # 根据 not custom_role 选择对应业务分支。
        if not custom_role:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("ROLE_NOT_FOUND", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 create_user 获取 result，供后续业务分支继续处理。
            result = await UserService.create_user(
                db,
                username=body.username,
                password=body.password,
                email=body.email,
                employee_no=body.employee_no,
                role=body.role,
                enterprise_id=_enterprise_id,
                department_id=_dept_id,
                position=body.position,
                custom_role_id=body.custom_role_id,
                requests_per_minute=body.requests_per_minute,
                max_concurrency=body.max_concurrency,
            )
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="user.create",
                target_type="user",
                target_id=result["id"],
                detail={"username": body.username, "role": body.role},
                enterprise_id=_enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(
        select(User)
        .options(
            selectinload(User.enterprise_rel),
            selectinload(User.department),
            selectinload(User.custom_role),
        )
        .where(User.id == result.get("id"))
    )
    # 调用 scalar_one 获取 user，供后续业务分支继续处理。
    user = r.scalar_one()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=user.to_dict(), message_key="COMMON_CREATED")


# 业务意图：Update the gateway request limits for one manageable user.
@router.patch("/users/{user_id}/limits")
async def update_user_limits(
    user_id: int,
    body: UserRateLimitUpdateRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Update the gateway request limits for one manageable user."""
    # 根据 _cannot_manage_users(current_user) 选择对应业务分支。
    if _cannot_manage_users(current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 根据 body.requests_per_minute is None and body.max_concurrency is None 选择对应业务分支。
    if body.requests_per_minute is None and body.max_concurrency is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("COMMON_NO_UPDATE_FIELDS", 400)

    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = r.scalar_one_or_none()
    # 根据 not user 选择对应业务分支。
    if not user:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_NOT_FOUND", 404)
    # 根据 not _can_manage_user(current_user, user) 选择对应业务分支。
    if not _can_manage_user(current_user, user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)

    # 调用 model_dump 获取 update_kwargs，供后续业务分支继续处理。
    update_kwargs = body.model_dump(exclude_none=True)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 update_user 完成当前阶段的外部交互或状态处理。
            await UserService.update_user(db, user_id, **update_kwargs)
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="user.rate_limit.update",
                target_type="user",
                target_id=user_id,
                detail={"updated_fields": update_kwargs},
                enterprise_id=current_user.enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(exc.raw_message, exc.code)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(
        select(User)
        .options(
            selectinload(User.enterprise_rel),
            selectinload(User.department),
            selectinload(User.custom_role),
        )
        .where(User.id == user_id)
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=r.scalar_one().to_dict(), message_key="COMMON_UPDATED")


# 业务意图：Apply one or both gateway limits to up to 500 manageable users.
@router.post("/users/limits/batch")
async def batch_update_user_limits(
    body: UserRateLimitBatchUpdateRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Apply one or both gateway limits to up to 500 manageable users."""
    # 根据 _cannot_manage_users(current_user) 选择对应业务分支。
    if _cannot_manage_users(current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 根据 body.requests_per_minute is None and body.max_concurrency is None 选择对应业务分支。
    if body.requests_per_minute is None and body.max_concurrency is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("COMMON_NO_UPDATE_FIELDS", 400)

    # 调用 list 获取 user_ids，供后续业务分支继续处理。
    user_ids = list(dict.fromkeys(body.user_ids))
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(User).where(User.id.in_(user_ids), User.deleted_at.is_(None)))
    # 调用 all 获取 users，供后续业务分支继续处理。
    users = r.scalars().all()
    # 准备 found_ids，作为当前流程的中间状态或输出数据。
    found_ids = {user.id for user in users}
    # 根据 len(found_ids) != len(user_ids) 选择对应业务分支。
    if len(found_ids) != len(user_ids):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_NOT_FOUND", 404)
    # 根据 any((not _can_manage_user(current_user, user) for user in users)) 选择对应业务分支。
    if any(not _can_manage_user(current_user, user) for user in users):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)

    # 调用 model_dump 获取 update_kwargs，供后续业务分支继续处理。
    update_kwargs = body.model_dump(exclude_none=True, exclude={"user_ids"})
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with transactional_session(db):
        # 调用 update_user_limits_batch 获取 updated，供后续业务分支继续处理。
        updated = await UserService.update_user_limits_batch(
            db,
            user_ids,
            requests_per_minute=body.requests_per_minute,
            max_concurrency=body.max_concurrency,
        )
        # 调用 log 完成当前阶段的外部交互或状态处理。
        await AuditService.log(
            db,
            user_id=current_user.id,
            action="user.rate_limit.batch_update",
            target_type="user",
            detail={"user_ids": user_ids, "updated_fields": update_kwargs},
            enterprise_id=current_user.enterprise_id,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={"updated_count": len(updated), "user_ids": user_ids},
        message_key="COMMON_UPDATED",
    )


# 业务意图：获取指定用户的详细信息。
@router.get("/users/{user_id}")
async def get_user(user_id: int, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Any:
    """
    获取指定用户的详细信息。

    根据当前用户角色和权限范围过滤，只能查看自己有权限管理的用户详情。

    Args:
        user_id (int): 目标用户的ID（路径参数）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含用户详细信息的成功响应

    Raises:
        403: 员工用户调用或无权管理目标用户时返回权限不足错误
        404: 用户不存在时返回
    """
    # 根据 _cannot_manage_users(current_user) 选择对应业务分支。
    if _cannot_manage_users(current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(
        select(User)
        .options(
            selectinload(User.enterprise_rel),
            selectinload(User.department),
            selectinload(User.custom_role),
        )
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = r.scalar_one_or_none()
    # 根据 not user 选择对应业务分支。
    if not user:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_NOT_FOUND", 404)
    # 根据 not _can_manage_user(current_user, user) 选择对应业务分支。
    if not _can_manage_user(current_user, user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=user.to_dict())


# 业务意图：更新指定用户的信息（邮箱、职位、状态等）。
@router.put("/users/{user_id}")
async def update_user(
    user_id: int, body: UserUpdateRequest, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Any:
    """
    更新指定用户的信息（邮箱、职位、状态等）。

    支持更新的字段包括邮箱、职位、启用状态、部门（企业主可更新）、自定义角色。
    更新时会校验邮箱唯一性，企业主可为用户调整所属部门。
    所有更新操作均记录审计日志。

    Args:
        user_id (int): 目标用户的ID（路径参数）
        body (UserUpdateRequest): 更新请求体，包含邮箱、职位、启用状态、部门ID、自定义角色ID等可选字段
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含更新后用户信息的成功响应，message 为"用户更新成功"

    Raises:
        400: 邮箱已被其他用户使用或自定义角色不存在
        403: 员工用户调用或无权管理目标用户时返回
        404: 用户不存在时返回
    """
    # 根据 _cannot_manage_users(current_user) 选择对应业务分支。
    if _cannot_manage_users(current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = r.scalar_one_or_none()
    # 根据 not user 选择对应业务分支。
    if not user:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_NOT_FOUND", 404)
    # 根据 not _can_manage_user(current_user, user) 选择对应业务分支。
    if not _can_manage_user(current_user, user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 根据 body.role is not None and body.role != user.role and (not _can_create_role(curren… 选择对应业务分支。
    if body.role is not None and body.role != user.role and not _can_create_role(current_user, body.role):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_UPDATE_DENIED", 403)
    # 根据 body.email is not None 选择对应业务分支。
    if body.email is not None:
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(User).where(User.email == body.email, User.id != user_id))
        # 根据 r.scalar_one_or_none() 选择对应业务分支。
        if r.scalar_one_or_none():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("USER_EMAIL_EXISTS", 400)
    # 根据 body.custom_role_id is not None and body.custom_role_id > 0 选择对应业务分支。
    if body.custom_role_id is not None and body.custom_role_id > 0:
        # 调用 _get_assignable_custom_role 获取 custom_role，供后续业务分支继续处理。
        custom_role = await _get_assignable_custom_role(db, body.custom_role_id, user.enterprise_id)
        # 根据 not custom_role 选择对应业务分支。
        if not custom_role:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("ROLE_NOT_FOUND", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 model_dump 获取 update_kwargs，供后续业务分支继续处理。
            update_kwargs = body.model_dump(exclude_none=True)
            # 仅恢复显式提交的三个可清空资料字段；省略以及其他字段的 None 仍表示不修改。
            for field in ("email", "employee_no", "position"):
                # 依据 field、body.model_fields_set 区分处理路径，保证 update_user 只执行适用分支
                if field in body.model_fields_set:
                    # 经 getattr 取得 update_kwargs[field]，供 update_user 后续步骤使用
                    update_kwargs[field] = getattr(body, field)
            # 按稳定顺序锁定操作者与目标，权限检查与写入必须使用同一最新快照。
            actor_version = current_user.auth_version or 0
            # 启用与许可导入遵循一致锁序，资料编辑和停用不依赖许可有效性。
            if body.is_active is True:
                # 等待 lock_user_admission 完成 update_user 此阶段的边界操作
                await lock_user_admission(db)
            # 按此处筛选与映射规则准备 locked，限定后续处理的数据范围
            locked = {uid: await two_factor.locked_user(db, uid) for uid in sorted({current_user.id, user_id})}
            # 为 update_user 固定 (actor, user) 的成员与顺序，后续处理以此集合为边界
            actor, user = locked[current_user.id], locked[user_id]
            # 操作者被撤销或权限范围改变后，本次编辑不能沿用旧授权。
            if (actor.auth_version or 0) != actor_version or not actor.is_active or not _can_manage_user(actor, user):
                # 终止 update_user 此条失败路径，将异常交给调用方决定后续处理
                raise BusinessError("AUTH_PERMISSION_DENIED", 403)
            # 普通编辑不迁移租户：项目成员关系、额度和历史凭据不能随一个企业 ID 隐式搬迁。
            if body.enterprise_id is not None and body.enterprise_id != user.enterprise_id:
                # 终止 update_user 此条失败路径，将异常交给调用方决定后续处理
                raise BusinessError("AUTH_PERMISSION_DENIED", 403)
            # 部门管理员只能保留本部门员工；企业主/系统管理员也只能选择当前企业的有效部门。
            if body.department_id is not None:
                # 用 actor.is_department_admin、body.department_id、actor.department_id 守住此处前置约束，不满足合法路径时立即拒绝继续
                if actor.is_department_admin() and body.department_id != actor.department_id:
                    # 终止 update_user 此条失败路径，将异常交给调用方决定后续处理
                    raise BusinessError("AUTH_PERMISSION_DENIED", 403)
                # 异步调用完成后保留 department，供 update_user 后续步骤使用
                department = await db.scalar(
                    select(Department)
                    .where(
                        Department.id == body.department_id,
                        Department.enterprise_id == user.enterprise_id,
                        Department.status == "active",
                    )
                    .with_for_update()
                )
                # 用 department 守住此处前置约束，不满足合法路径时立即拒绝继续
                if department is None:
                    # 终止 update_user 此条失败路径，将异常交给调用方决定后续处理
                    raise BusinessError("USER_DEPARTMENT_NOT_FOUND", 400)
            # 锁内再次核对角色，防止等待锁时操作者被降权或目标被提升。
            if body.role is not None and body.role != user.role and not _can_create_role(actor, body.role):
                # 终止 update_user 此条失败路径，将异常交给调用方决定后续处理
                raise BusinessError("ROLE_UPDATE_DENIED", 403)
            # 用 body.custom_role_id、user.enterprise_id、_get_assignable_custom_ro… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if (
                body.custom_role_id is not None
                and body.custom_role_id > 0
                and (
                    user.enterprise_id is None
                    or await _get_assignable_custom_role(db, body.custom_role_id, user.enterprise_id) is None
                )
            ):
                # 终止 update_user 此条失败路径，将异常交给调用方决定后续处理
                raise BusinessError("ROLE_NOT_FOUND", 400)
            # 调用 update_user 完成当前阶段的外部交互或状态处理。
            await UserService.update_user(db, user_id, **update_kwargs)
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="user.update",
                target_type="user",
                target_id=user_id,
                detail={"updated_fields": update_kwargs},
                enterprise_id=current_user.enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(
        select(User)
        .options(
            selectinload(User.enterprise_rel),
            selectinload(User.department),
            selectinload(User.custom_role),
        )
        .where(User.id == user_id)
    )
    # 调用 scalar_one 获取 user，供后续业务分支继续处理。
    user = r.scalar_one()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=user.to_dict(), message_key="COMMON_UPDATED")


# 业务意图：删除指定用户，根据 DELETE_MODE 配置执行物理删除或逻辑禁用。
@router.delete("/users/{user_id}")
async def delete_user(user_id: int, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Any:
    """
    删除指定用户，根据 DELETE_MODE 配置执行物理删除或逻辑禁用。

    执行删除前会检查：
    - 不能删除当前登录用户自身
    - 必须有管理目标用户的权限
    删除时先清除用户的自定义角色关联，然后调用 perform_delete 工具函数执行删除操作。
    操作成功后会记录审计日志。

    Args:
        user_id (int): 要删除的目标用户ID（路径参数）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 成功响应，message 根据 DELETE_MODE 配置返回"用户已禁用"或"用户已删除"

    Raises:
        400: 尝试删除当前登录用户自身时返回
        403: 员工用户调用或无权管理目标用户时返回
        404: 用户不存在时返回
    """
    # 根据 _cannot_manage_users(current_user) 选择对应业务分支。
    if _cannot_manage_users(current_user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = r.scalar_one_or_none()
    # 根据 not user 选择对应业务分支。
    if not user:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_NOT_FOUND", 404)
    # 根据 user.id == current_user.id 选择对应业务分支。
    if user.id == current_user.id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_CANNOT_DELETE_SELF", 400)
    # 根据 not _can_manage_user(current_user, user) 选择对应业务分支。
    if not _can_manage_user(current_user, user):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 delete_user 完成当前阶段的外部交互或状态处理。
            await UserService.delete_user(db, user_id)
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="user.delete",
                target_type="user",
                target_id=user.id,
                detail={"username": user.username, "role": user.role},
                enterprise_id=current_user.enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code)
    # 准备 msg_key，作为当前流程的中间状态或输出数据。
    msg_key = "USER_DISABLED" if settings.DELETE_MODE == "logical" else "COMMON_DELETED"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(message_key=msg_key)
