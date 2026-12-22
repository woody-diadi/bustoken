"""
角色管理路由模块

提供自定义角色的增删改查以及权限管理 API 接口。
包含角色列表查询、创建自定义角色、权限列表获取、角色详情查看、
角色更新和删除等功能。不同角色的用户拥有不同的权限范围和创建能力。
"""

# 模块说明：实现 roles 的职责、边界和可观察行为。

# 装配 Any 依赖，使 roles 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query, Request

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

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

# 复用共享边界 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role, validate_permissions

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import (
    FUNCTION_PERMISSION_PREFIX,
    build_application_permission_catalog,
    get_creator_max_permissions,
    is_permission_key,
)

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.platform.services.role_service，避免在本模块复制其规则
from app.domains.platform.services.role_service import RoleService

# 复用共享边界 app.utils.db_utils，避免在本模块复制其规则
from app.utils.db_utils import escape_like


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/roles", tags=["角色管理"])


# 业务意图：获取用户的创建者角色标识，用于权限范围判定。
def _get_creator_role(user) -> str:
    """
    获取用户的创建者角色标识，用于权限范围判定。

    根据用户的角色类型返回对应的字符串标识，用于后续判断该用户
    在创建或编辑角色时拥有哪些最大权限范围。

    Args:
        user: 用户对象

    Returns:
        str: 角色标识，取值包括 'admin'、'enterprise_owner'、'department_admin'、'employee'
    """
    # 根据 user.is_admin() 选择对应业务分支。
    if user.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "admin"
    # 根据 user.is_enterprise_owner() 选择对应业务分支。
    if user.is_enterprise_owner():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "enterprise_owner"
    # 根据 user.is_department_admin() 选择对应业务分支。
    if user.is_department_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "department_admin"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "employee"


# 业务意图：Return the live function catalogue and permissions assignable by a creator.
def _permission_context(request: Request, creator_role: str) -> tuple[dict[str, Any], list[str]]:
    """Return the live function catalogue and permissions assignable by a creator."""
    # 调用 build_function_permission_catalog 获取 catalog，供后续业务分支继续处理。
    catalog = build_application_permission_catalog(request.app.routes)
    # 调用 get_creator_max_permissions 获取 maximum，供后续业务分支继续处理。
    maximum = get_creator_max_permissions(creator_role, catalog["all_permissions"])
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return catalog, maximum


# 业务意图：Check assignment scope without maintaining a second permission registry.
def _can_assign_permission(permission: Any, creator_role: str, maximum: set[str]) -> bool:
    """Check assignment scope without maintaining a second permission registry."""
    # 根据 creator_role not in {'admin', 'enterprise_owner', 'department_admin'} 选择对应业务分支。
    if creator_role not in {"admin", "enterprise_owner", "department_admin"}:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 not is_permission_key(permission) 选择对应业务分支。
    if not is_permission_key(permission):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 permission.startswith(FUNCTION_PERMISSION_PREFIX) 选择对应业务分支。
    if permission.startswith(FUNCTION_PERMISSION_PREFIX):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return permission in maximum
    # Menu keys come from the front-end navigation source; other namespaces were rejected above.
    return True


# 业务意图：检查当前用户是否有权访问或编辑指定角色。
def _check_role_access(current: User, role: Role, for_edit: bool = False) -> bool:
    """
    检查当前用户是否有权访问或编辑指定角色。

    不同角色的访问规则：
    - 系统管理员可以访问所有角色，但不能编辑系统管理员角色
    - 企业主可以访问系统角色（只读）和所属企业的自定义角色，只能编辑所属企业的角色
    - 部门管理员只能访问与自己相关的角色，只能编辑自己创建的角色

    Args:
        current: 当前登录用户对象
        role: 目标角色对象
        for_edit (bool): 是否为编辑操作，编辑时权限检查更严格，默认为 False

    Returns:
        bool: 有权访问或编辑返回 True，否则返回 False
    """
    # 根据 current.is_admin() 选择对应业务分支。
    if current.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return not (for_edit and role.code == "system_admin")
    # 根据 role.is_system 选择对应业务分支。
    if role.is_system:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 current.is_enterprise_owner() 选择对应业务分支。
    if current.is_enterprise_owner():
        # 根据 for_edit 选择对应业务分支。
        if for_edit:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return role.enterprise_id == current.enterprise_id
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return role.enterprise_id is None or role.enterprise_id == current.enterprise_id
    # 根据 current.is_department_admin() 选择对应业务分支。
    if current.is_department_admin():
        # 根据 role.enterprise_id is not None and role.enterprise_id != current.enterprise_id 选择对应业务分支。
        if role.enterprise_id is not None and role.enterprise_id != current.enterprise_id:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 根据 for_edit 选择对应业务分支。
        if for_edit:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return role.created_by == current.id
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return False


# 业务意图：获取所有可用权限列表及当前用户的最大权限范围。
@router.get("/permissions")
async def get_permissions(request: Request, current_user=Depends(get_current_user)) -> Any:
    """
    获取所有可用权限列表及当前用户的最大权限范围。

    返回系统中定义的所有权限键列表，以及根据当前用户角色计算出的
    最大可分配权限列表和各系统角色对应的权限配置。员工用户无权访问。

    Args:
        current_user: 当前登录用户（由依赖注入提供）

    Returns:
        dict: 包含 all_permissions（所有权限列表）、my_max_permissions（当前用户最大权限范围）、
              system_role_permissions（系统角色权限映射）的成功响应

    Raises:
        403: 员工用户调用时返回
    """
    # 根据 current_user.is_employee() 选择对应业务分支。
    if current_user.is_employee():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 _get_creator_role 获取 creator_role，供后续业务分支继续处理。
    creator_role = _get_creator_role(current_user)
    # 调用 _permission_context 获取 (catalog, my_max_perms)，供后续业务分支继续处理。
    catalog, my_max_perms = _permission_context(request, creator_role)
    # 准备 system_role_permissions，作为当前流程的中间状态或输出数据。
    system_role_permissions = {
        role_code: catalog["all_permissions"]
        for role_code in (
            "system_admin",
            "system_enterprise_owner",
            "system_department_admin",
            "system_project_manager",
            "system_employee",
        )
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            "all_permissions": catalog["all_permissions"],
            "permission_groups": catalog["permission_groups"],
            "my_max_permissions": my_max_perms,
            "system_role_permissions": system_role_permissions,
        }
    )


# 业务意图：获取角色列表，支持分页和关键字搜索。
@router.get("")
async def list_roles(
    page: int = Query(1),
    per_page: int = Query(50),
    keyword: str = Query(""),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    获取角色列表，支持分页和关键字搜索。

    根据用户角色过滤可见的角色数据：
    - 系统管理员可见所有角色
    - 企业主可见系统角色和所属企业的角色
    - 部门管理员可见系统角色和与自己相关的角色
    - 员工无权限访问

    Args:
        page (int): 页码，从1开始，默认1
        per_page (int): 每页条数，默认50
        keyword (str): 搜索关键字，模糊匹配角色名称或代码，可选
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含角色列表、总数、页码和每页条数的成功响应

    Raises:
        403: 员工用户调用时返回
    """
    # 根据 current_user.is_employee() 选择对应业务分支。
    if current_user.is_employee():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 where 获取 stmt，供后续业务分支继续处理。
    stmt = select(Role).where(Role.deleted_at.is_(None))
    # 根据 not current_user.is_admin() 选择对应业务分支。
    if not current_user.is_admin():
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(
            Role.code != "system_admin",
            or_(
                Role.is_system.is_(True), Role.enterprise_id == current_user.enterprise_id, Role.enterprise_id.is_(None)
            ),
        )
    # 根据 keyword 选择对应业务分支。
    if keyword:
        # 调用 escape_like 获取 escaped_keyword，供后续业务分支继续处理。
        escaped_keyword = escape_like(keyword)
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(or_(Role.name.like(f"%{escaped_keyword}%"), Role.code.like(f"%{escaped_keyword}%")))
    # Role IDs are the stable creation order; keep the oldest role first for every user.
    stmt = stmt.order_by(Role.id.asc())
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(stmt.offset((page - 1) * per_page).limit(per_page))
    # 调用 all 获取 roles，供后续业务分支继续处理。
    roles = r.scalars().all()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={"roles": [role.to_dict() for role in roles], "total": len(roles), "page": page, "per_page": per_page}
    )


# 业务意图：创建自定义角色，校验权限越权和必填字段。
@router.post("")
async def add_role(
    request: Request,
    body: dict,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    创建自定义角色，校验权限越权和必填字段。

    创建角色时会依次检查：
    - 名称（name）为必填字段
    - 分配的权限不能超出创建者自身的最大权限范围（防越权）
    - 权限项必须全部有效
    - 角色代码在相同企业下不能重复
    创建成功后记录审计日志。

    Args:
        body (dict): 请求体，包含 name（必填）、code（可选，自动生成）、description（可选）、
                    permissions（权限列表，可选）、is_active（可选）、enterprise_id（可选，系统管理员指定）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含新创建角色信息的成功响应，message 为"角色创建成功"

    Raises:
        400: 缺少必填字段、权限配置无效、角色代码重复
        403: 权限不足或权限越界
    """
    # 根据 current_user.is_employee() 选择对应业务分支。
    if current_user.is_employee():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_EMPLOYEE_CANNOT_CREATE", 403)
    # 根据 not body.get('name') 选择对应业务分支。
    if not body.get("name"):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("MISSING_REQUIRED_FIELD_NAME", 400)
    # 调用 _get_creator_role 获取 creator_role，供后续业务分支继续处理。
    creator_role = _get_creator_role(current_user)
    # 调用 _permission_context 获取 (catalog, my_max_perms)，供后续业务分支继续处理。
    catalog, my_max_perms = _permission_context(request, creator_role)
    # 调用 set 获取 my_max_set，供后续业务分支继续处理。
    my_max_set = set(my_max_perms)
    # 调用 get 获取 permissions，供后续业务分支继续处理。
    permissions = body.get("permissions", [])
    # 遍历 permissions，逐项执行当前集合的处理逻辑。
    for p in permissions:
        # 根据 not _can_assign_permission(p, creator_role, my_max_set) 选择对应业务分支。
        if not _can_assign_permission(p, creator_role, my_max_set):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("ROLE_PERMISSION_OUT_OF_SCOPE", 403, permission=p)
    # 根据 not validate_permissions(permissions, available_function_permissions=catalog['all… 选择对应业务分支。
    if not validate_permissions(
        permissions,
        available_function_permissions=catalog["all_permissions"],
    ):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_PERMISSIONS_INVALID", 400)
    # 根据 current_user.is_admin() 选择对应业务分支。
    if current_user.is_admin():
        # 调用 get 获取 enterprise_id，供后续业务分支继续处理。
        enterprise_id = body.get("enterprise_id")
    # 根据 current_user.is_enterprise_owner() or current_user.is_department_admin() 选择对应业务分支。
    elif current_user.is_enterprise_owner() or current_user.is_department_admin():
        # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
        enterprise_id = current_user.enterprise_id
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
        enterprise_id = None
    # 准备 code，作为当前流程的中间状态或输出数据。
    code = body.get("code") or f"custom_{current_user.id}_{enterprise_id}"
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(Role).where(Role.code == code, Role.enterprise_id == enterprise_id))
    # 根据 r.scalar_one_or_none() 选择对应业务分支。
    if r.scalar_one_or_none():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_CODE_EXISTS", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 create_role 获取 result，供后续业务分支继续处理。
            result = await RoleService.create_role(
                db,
                name=body["name"],
                code=code,
                description=body.get("description"),
                permissions=permissions,
                is_system=False,
                is_active=body.get("is_active", True),
                enterprise_id=enterprise_id,
                created_by=current_user.id,
            )
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="role.create",
                target_type="role",
                detail={"name": body["name"]},
                enterprise_id=enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(Role).where(Role.id == result.get("id")))
    # 调用 scalar_one 获取 role，供后续业务分支继续处理。
    role = r.scalar_one()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=role.to_dict(), message_key="COMMON_CREATED")


# 业务意图：获取指定角色的详细信息。
@router.get("/{role_id}")
async def get_role(role_id: int, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Any:
    """
    获取指定角色的详细信息。

    返回角色的名称、代码、描述、权限列表、启用状态等信息。
    访问时会校验当前用户是否有查看该角色的权限。

    Args:
        role_id (int): 目标角色的ID（路径参数）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含角色详细信息的成功响应

    Raises:
        403: 员工用户调用或无权访问该角色时返回
        404: 角色不存在时返回
    """
    # 根据 current_user.is_employee() 选择对应业务分支。
    if current_user.is_employee():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(Role).where(Role.id == role_id, Role.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 role，供后续业务分支继续处理。
    role = r.scalar_one_or_none()
    # 根据 not role 选择对应业务分支。
    if not role:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_NOT_FOUND", 404)
    # 根据 not _check_role_access(current_user, role) 选择对应业务分支。
    if not _check_role_access(current_user, role):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=role.to_dict())


# 业务意图：更新指定角色的名称、描述、权限等信息。
@router.put("/{role_id}")
async def update_role(
    request: Request,
    role_id: int,
    body: dict,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    更新指定角色的名称、描述、权限等信息。

    更新时会校验：
    - 是否有编辑该角色的权限
    - 如果更新权限，则校验新权限不超出创建者的最大权限范围
    - 权限项必须全部有效
    更新操作记录审计日志。

    Args:
        role_id (int): 目标角色的ID（路径参数）
        body (dict): 请求体，可选字段包括 name、description、permissions、is_active
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含更新后角色信息的成功响应，message 为"角色更新成功"

    Raises:
        400: 权限配置无效
        403: 无权编辑该角色或权限越界
        404: 角色不存在时返回
    """
    # 根据 current_user.is_employee() 选择对应业务分支。
    if current_user.is_employee():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(Role).where(Role.id == role_id, Role.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 role，供后续业务分支继续处理。
    role = r.scalar_one_or_none()
    # 根据 not role 选择对应业务分支。
    if not role:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_NOT_FOUND", 404)
    # 根据 not _check_role_access(current_user, role, for_edit=True) 选择对应业务分支。
    if not _check_role_access(current_user, role, for_edit=True):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_UPDATE_DENIED", 403)
    # 根据 'permissions' in body 选择对应业务分支。
    if "permissions" in body:
        # 调用 _get_creator_role 获取 creator_role，供后续业务分支继续处理。
        creator_role = _get_creator_role(current_user)
        # 调用 _permission_context 获取 (catalog, my_max_perms)，供后续业务分支继续处理。
        catalog, my_max_perms = _permission_context(request, creator_role)
        # 调用 set 获取 my_max_set，供后续业务分支继续处理。
        my_max_set = set(my_max_perms)
        # 遍历 body['permissions']，逐项执行当前集合的处理逻辑。
        for p in body["permissions"]:
            # 根据 not _can_assign_permission(p, creator_role, my_max_set) 选择对应业务分支。
            if not _can_assign_permission(p, creator_role, my_max_set):
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return error("ROLE_PERMISSION_OUT_OF_SCOPE", 403, permission=p)
        # 根据 not validate_permissions(body['permissions'], available_function_permissions=cata… 选择对应业务分支。
        if not validate_permissions(
            body["permissions"],
            available_function_permissions=catalog["all_permissions"],
        ):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("ROLE_PERMISSIONS_INVALID", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 update_role 完成当前阶段的外部交互或状态处理。
            await RoleService.update_role(
                db,
                role_id,
                **{k: v for k, v in body.items() if k in ("name", "description", "permissions", "is_active")},
            )
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="role.update",
                target_type="role",
                target_id=role.id,
                detail={"updated_fields": list(body.keys())},
                enterprise_id=current_user.enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(Role).where(Role.id == role_id))
    # 调用 scalar_one 获取 role，供后续业务分支继续处理。
    role = r.scalar_one()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=role.to_dict(), message_key="COMMON_UPDATED")


# 业务意图：删除指定角色，删除前检查是否有用户关联。
@router.delete("/{role_id}")
async def delete_role(role_id: int, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Any:
    """
    删除指定角色，删除前检查是否有用户关联。

    如果有用户仍关联到此角色，则禁止删除并提示关联用户数量。
    只有有权编辑该角色的用户才能执行删除操作。删除操作记录审计日志。

    Args:
        role_id (int): 目标角色的ID（路径参数）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 成功响应，message 为"角色已删除"

    Raises:
        400: 角色下仍有用户关联时返回
        403: 无权删除该角色时返回
        404: 角色不存在时返回
    """
    # 根据 current_user.is_employee() 选择对应业务分支。
    if current_user.is_employee():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(Role).where(Role.id == role_id, Role.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 role，供后续业务分支继续处理。
    role = r.scalar_one_or_none()
    # 根据 not role 选择对应业务分支。
    if not role:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_NOT_FOUND", 404)
    # 根据 not _check_role_access(current_user, role, for_edit=True) 选择对应业务分支。
    if not _check_role_access(current_user, role, for_edit=True):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_DELETE_DENIED", 403)
    # 调用 execute 获取 r，供后续业务分支继续处理。
    count_result = await db.execute(
        select(func.count(User.id)).where(User.custom_role_id == role.id, User.deleted_at.is_(None))
    )
    # 调用 scalar 获取 assigned_count，供后续业务分支继续处理。
    assigned_count = count_result.scalar_one()
    # 根据 assigned_count > 0 选择对应业务分支。
    if assigned_count > 0:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("ROLE_HAS_USERS", 400, count=assigned_count)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 delete_role 完成当前阶段的外部交互或状态处理。
            await RoleService.delete_role(db, role_id)
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="role.delete",
                target_type="role",
                target_id=role_id,
                detail={"name": role.name},
                enterprise_id=current_user.enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(message_key="ROLE_DELETED")
