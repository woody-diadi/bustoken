"""
IP白名单路由模块

提供IP白名单的增删改查 API 接口，用于管理不同场景下的IP访问控制。
支持两种白名单类型：proxy_api（代理接口）、admin_login（后台登录及管理API）。

权限规则：
- 系统级规则（enterprise_id为NULL）只能通过数据库配置，API不允许操作
- 企业级规则：admin可操作所有企业，enterprise_owner只能操作自己企业
"""

# 模块说明：实现 ip_whitelist 的职责、边界和可观察行为。

# 装配 suppress 依赖，使 ip_whitelist 使用标准接口完成其职责
from contextlib import suppress

# 装配 Any 依赖，使 ip_whitelist 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Query

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func as sql_func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.core.ip_whitelist，避免在本模块复制其规则
from app.core.ip_whitelist import normalize_allowed_ips

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用共享边界 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
from app.domains.platform.models.ip_whitelist import IpWhitelist

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.platform.services.ip_whitelist_service，避免在本模块复制其规则
from app.domains.platform.services.ip_whitelist_service import IpWhitelistService

# 复用共享边界 app.utils.db_utils，避免在本模块复制其规则
from app.utils.db_utils import escape_like


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1/ip-whitelist", tags=["IP白名单"])

# 准备 VALID_TYPES，作为当前流程的中间状态或输出数据。
VALID_TYPES = ["proxy_api", "admin_login"]


# 业务意图：检查用户是否有权限操作IP白名单。
def _check_permission(current_user) -> tuple[bool, Any]:
    """检查用户是否有权限操作IP白名单。

    admin和enterprise_owner都有权限，但操作范围不同。

    Returns:
        (是否有权限, 错误响应) 元组，有权限时错误响应为None
    """
    # 根据 current_user.is_admin() or current_user.is_enterprise_owner() 选择对应业务分支。
    if current_user.is_admin() or current_user.is_enterprise_owner():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True, None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return False, error("AUTH_PERMISSION_DENIED", 403)


# 业务意图：获取IP白名单列表，支持按类型、企业、名称和启用状态过滤。
@router.get("")
async def list_whitelists(
    whitelist_type: str = Query(""),
    enterprise_id: str = Query(""),
    keyword: str = Query(""),
    is_active: str = Query(""),
    page: int = Query(1),
    per_page: int = Query(20),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    获取IP白名单列表，支持按类型、企业、名称和启用状态过滤。

    权限规则：
    - admin：可查看所有企业级规则
    - enterprise_owner：只能查看自己企业的规则
    - 系统级规则（enterprise_id为NULL）不在列表中显示（只能数据库配置）

    Args:
        whitelist_type (str): 白名单类型过滤，可选值：proxy_api、admin_login
        enterprise_id (str): 企业ID过滤（仅admin可用）
        keyword (str): 名称模糊搜索
        is_active (str): 启用状态过滤，可选值："true" 或 "false"
        page (int): 页码，从1开始，默认1
        per_page (int): 每页条数，默认20
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含白名单列表、总数、页码和每页条数的成功响应

    Raises:
        403: 非管理员/企业主访问时返回
    """
    # 调用 _check_permission 获取 (ok, resp)，供后续业务分支继续处理。
    ok, resp = _check_permission(current_user)
    # 根据 not ok 选择对应业务分支。
    if not ok:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resp

    # 调用 where 获取 stmt，供后续业务分支继续处理。
    stmt = select(IpWhitelist).where(IpWhitelist.deleted_at.is_(None))

    # 系统级规则不显示（只能数据库配置）
    stmt = stmt.where(IpWhitelist.enterprise_id.isnot(None))

    # enterprise_owner只能查看自己企业的规则
    if current_user.is_enterprise_owner():
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(IpWhitelist.enterprise_id == current_user.enterprise_id)
    # 根据 enterprise_id 选择对应业务分支。
    elif enterprise_id:
        # admin可以按企业筛选
        with suppress(ValueError):
            # 调用 where 获取 stmt，供后续业务分支继续处理。
            stmt = stmt.where(IpWhitelist.enterprise_id == int(enterprise_id))

    # 根据 whitelist_type and whitelist_type in VALID_TYPES 选择对应业务分支。
    if whitelist_type and whitelist_type in VALID_TYPES:
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(IpWhitelist.whitelist_type == whitelist_type)

    # 根据 keyword 选择对应业务分支。
    if keyword:
        # 调用 escape_like 获取 escaped_keyword，供后续业务分支继续处理。
        escaped_keyword = escape_like(keyword)
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(IpWhitelist.name.like(f"%{escaped_keyword}%"))

    # 根据 is_active 选择对应业务分支。
    if is_active:
        # 调用 where 获取 stmt，供后续业务分支继续处理。
        stmt = stmt.where(IpWhitelist.is_active == (is_active.lower() == "true"))

    # 调用 order_by 获取 stmt，供后续业务分支继续处理。
    stmt = stmt.order_by(IpWhitelist.created_at.desc())

    # 获取总数
    count_stmt = (
        select(sql_func.count())
        .select_from(IpWhitelist)
        .where(IpWhitelist.deleted_at.is_(None), IpWhitelist.enterprise_id.isnot(None))
    )
    # 根据 current_user.is_enterprise_owner() 选择对应业务分支。
    if current_user.is_enterprise_owner():
        # 调用 where 获取 count_stmt，供后续业务分支继续处理。
        count_stmt = count_stmt.where(IpWhitelist.enterprise_id == current_user.enterprise_id)
    # 根据 enterprise_id 选择对应业务分支。
    elif enterprise_id:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with suppress(ValueError):
            # 调用 where 获取 count_stmt，供后续业务分支继续处理。
            count_stmt = count_stmt.where(IpWhitelist.enterprise_id == int(enterprise_id))
    # 根据 whitelist_type and whitelist_type in VALID_TYPES 选择对应业务分支。
    if whitelist_type and whitelist_type in VALID_TYPES:
        # 调用 where 获取 count_stmt，供后续业务分支继续处理。
        count_stmt = count_stmt.where(IpWhitelist.whitelist_type == whitelist_type)
    # 根据 keyword 选择对应业务分支。
    if keyword:
        # 调用 escape_like 获取 escaped_keyword，供后续业务分支继续处理。
        escaped_keyword = escape_like(keyword)
        # 调用 where 获取 count_stmt，供后续业务分支继续处理。
        count_stmt = count_stmt.where(IpWhitelist.name.like(f"%{escaped_keyword}%"))
    # 根据 is_active 选择对应业务分支。
    if is_active:
        # 调用 where 获取 count_stmt，供后续业务分支继续处理。
        count_stmt = count_stmt.where(IpWhitelist.is_active == (is_active.lower() == "true"))

    # 调用 execute 获取 count_result，供后续业务分支继续处理。
    count_result = await db.execute(count_stmt)
    # 准备 total，作为当前流程的中间状态或输出数据。
    total = count_result.scalar() or 0

    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(stmt.offset((page - 1) * per_page).limit(per_page))
    # 调用 all 获取 whitelists，供后续业务分支继续处理。
    whitelists = r.scalars().all()

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={"items": [w.to_dict() for w in whitelists], "total": total, "page": page, "per_page": per_page}
    )


# 业务意图：添加新的IP白名单规则。
@router.post("")
async def add_whitelist(body: dict, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Any:
    """
    添加新的IP白名单规则。

    权限规则：
    - admin：可为任意企业创建规则
    - enterprise_owner：只能为自己企业创建规则
    - 系统级规则（enterprise_id为NULL）不允许通过API创建

    Args:
        body (dict): 请求体，包含 name（必填）、whitelist_type（必填）、allowed_ips（必填）、
                    enterprise_id（可选，enterprise_owner自动填充）、description（可选）、is_active（可选，默认True）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含新创建白名单信息的成功响应，message 为"白名单添加成功"

    Raises:
        400: 缺少必填字段或类型无效
        403: 权限不足或尝试创建系统级规则
        409: 同企业同类型记录已存在
    """
    # 调用 _check_permission 获取 (ok, resp)，供后续业务分支继续处理。
    ok, resp = _check_permission(current_user)
    # 根据 not ok 选择对应业务分支。
    if not ok:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resp

    # 根据 not body.get('name') or not body.get('whitelist_type') 选择对应业务分支。
    if not body.get("name") or not body.get("whitelist_type"):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("MISSING_FIELD_NAME_WHITELIST_TYPE", 400)

    # 根据 body['whitelist_type'] not in VALID_TYPES 选择对应业务分支。
    if body["whitelist_type"] not in VALID_TYPES:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("RULE_TYPE_INVALID", 400, types=", ".join(VALID_TYPES))

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 normalize_allowed_ips 获取 allowed_ips，供后续业务分支继续处理。
        allowed_ips = normalize_allowed_ips(body.get("allowed_ips"))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code, **e.kwargs)

    # 调用 get 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id = body.get("enterprise_id")

    # 系统级规则不允许通过API创建
    if not enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("GLOBAL_RULE_CREATE_DENIED", 403)

    # enterprise_owner只能为自己企业创建规则
    if current_user.is_enterprise_owner():
        # 根据 enterprise_id != current_user.enterprise_id 选择对应业务分支。
        if enterprise_id != current_user.enterprise_id:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("WHITELIST_SCOPE_ERROR", 403)
    # admin可以为任意企业创建，但需要验证enterprise_id是数字
    else:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 int 获取 enterprise_id，供后续业务分支继续处理。
            enterprise_id = int(enterprise_id)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (ValueError, TypeError):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("ENTERPRISE_ID_INVALID", 400)

    # 检查是否已存在同企业同类型的记录
    existing_stmt = select(IpWhitelist).where(
        IpWhitelist.whitelist_type == body["whitelist_type"],
        IpWhitelist.enterprise_id == enterprise_id,
        IpWhitelist.deleted_at.is_(None),
    )

    # 调用 execute 获取 existing_result，供后续业务分支继续处理。
    existing_result = await db.execute(existing_stmt)
    # 根据 existing_result.scalar_one_or_none() 选择对应业务分支。
    if existing_result.scalar_one_or_none():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("WHITELIST_DUPLICATE_TYPE", 409, type=body["whitelist_type"])

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 create_whitelist 获取 result，供后续业务分支继续处理。
            result = await IpWhitelistService.create_whitelist(
                db,
                name=body["name"],
                whitelist_type=body["whitelist_type"],
                allowed_ips=allowed_ips,
                enterprise_id=enterprise_id,
                description=body.get("description"),
                is_active=body.get("is_active", True),
            )
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="ip_whitelist.create",
                target_type="ip_whitelist",
                detail={"name": body["name"], "whitelist_type": body["whitelist_type"]},
                enterprise_id=enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code, **e.kwargs)

    # 清除缓存
    from app.core.cache.ip_whitelist_cache import invalidate_whitelist_cache

    # 调用 invalidate_whitelist_cache 完成当前阶段的外部交互或状态处理。
    await invalidate_whitelist_cache(body["whitelist_type"])

    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(IpWhitelist).where(IpWhitelist.id == result.get("id")))
    # 调用 scalar_one 获取 whitelist，供后续业务分支继续处理。
    whitelist = r.scalar_one()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=whitelist.to_dict(), message_key="COMMON_CREATED")


# 业务意图：获取指定IP白名单的详细信息。
@router.get("/{whitelist_id}")
async def get_whitelist(
    whitelist_id: int, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Any:
    """
    获取指定IP白名单的详细信息。

    权限规则：
    - admin：可查看任意企业级规则
    - enterprise_owner：只能查看自己企业的规则
    - 系统级规则不允许通过API查看

    Args:
        whitelist_id (int): 目标白名单的ID（路径参数）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含白名单详细信息的成功响应

    Raises:
        403: 权限不足
        404: 白名单不存在时返回
    """
    # 调用 _check_permission 获取 (ok, resp)，供后续业务分支继续处理。
    ok, resp = _check_permission(current_user)
    # 根据 not ok 选择对应业务分支。
    if not ok:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resp

    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(IpWhitelist).where(IpWhitelist.id == whitelist_id, IpWhitelist.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 whitelist，供后续业务分支继续处理。
    whitelist = r.scalar_one_or_none()

    # 根据 not whitelist 选择对应业务分支。
    if not whitelist:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("WHITELIST_NOT_FOUND", 404)

    # 系统级规则不允许通过API查看
    if not whitelist.enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("GLOBAL_RULE_VIEW_DENIED", 403)

    # enterprise_owner只能查看自己企业的规则
    if current_user.is_enterprise_owner() and whitelist.enterprise_id != current_user.enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("WHITELIST_VIEW_DENIED", 403)

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=whitelist.to_dict())


# 业务意图：更新指定IP白名单的配置。
@router.put("/{whitelist_id}")
async def update_whitelist(
    whitelist_id: int, body: dict, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Any:
    """
    更新指定IP白名单的配置。

    权限规则：
    - admin：可更新任意企业级规则
    - enterprise_owner：只能更新自己企业的规则
    - 系统级规则不允许通过API更新

    Args:
        whitelist_id (int): 目标白名单的ID（路径参数）
        body (dict): 请求体，可选字段包括 name、allowed_ips、description、is_active
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 包含更新后白名单信息的成功响应，message 为"白名单更新成功"

    Raises:
        400: allowed_ips格式错误
        403: 权限不足或尝试更新系统级规则
        404: 白名单不存在时返回
    """
    # 调用 _check_permission 获取 (ok, resp)，供后续业务分支继续处理。
    ok, resp = _check_permission(current_user)
    # 根据 not ok 选择对应业务分支。
    if not ok:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resp

    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(IpWhitelist).where(IpWhitelist.id == whitelist_id, IpWhitelist.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 whitelist，供后续业务分支继续处理。
    whitelist = r.scalar_one_or_none()

    # 根据 not whitelist 选择对应业务分支。
    if not whitelist:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("WHITELIST_NOT_FOUND", 404)

    # 系统级规则不允许通过API更新
    if not whitelist.enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("GLOBAL_RULE_UPDATE_DENIED", 403)

    # enterprise_owner只能更新自己企业的规则
    if current_user.is_enterprise_owner() and whitelist.enterprise_id != current_user.enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("WHITELIST_UPDATE_DENIED", 403)

    # 准备 update_kwargs，作为当前流程的中间状态或输出数据。
    update_kwargs = {k: v for k, v in body.items() if k in ("name", "allowed_ips", "description", "is_active")}
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 根据 'allowed_ips' in update_kwargs 选择对应业务分支。
        if "allowed_ips" in update_kwargs:
            # 调用 normalize_allowed_ips 获取 update_kwargs['allowed_ips']，供后续业务分支继续处理。
            update_kwargs["allowed_ips"] = normalize_allowed_ips(update_kwargs["allowed_ips"])
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with transactional_session(db):
            # 调用 update_whitelist 完成当前阶段的外部交互或状态处理。
            await IpWhitelistService.update_whitelist(db, whitelist_id, **update_kwargs)
            # 调用 log 完成当前阶段的外部交互或状态处理。
            await AuditService.log(
                db,
                user_id=current_user.id,
                action="ip_whitelist.update",
                target_type="ip_whitelist",
                target_id=whitelist_id,
                detail={"name": whitelist.name, "whitelist_type": whitelist.whitelist_type},
                enterprise_id=whitelist.enterprise_id,
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code, **e.kwargs)

    # 清除缓存
    from app.core.cache.ip_whitelist_cache import invalidate_whitelist_cache

    # 调用 invalidate_whitelist_cache 完成当前阶段的外部交互或状态处理。
    await invalidate_whitelist_cache(whitelist.whitelist_type)

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=whitelist.to_dict(), message_key="COMMON_UPDATED")


# 业务意图：删除指定IP白名单。
@router.delete("/{whitelist_id}")
async def delete_whitelist(
    whitelist_id: int, current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Any:
    """
    删除指定IP白名单。

    权限规则：
    - admin：可删除任意企业级规则
    - enterprise_owner：只能删除自己企业的规则
    - 系统级规则不允许通过API删除

    Args:
        whitelist_id (int): 目标白名单的ID（路径参数）
        current_user: 当前登录用户（由依赖注入提供）
        db (AsyncSession): 数据库会话（由依赖注入提供）

    Returns:
        dict: 成功响应，message 为"白名单已删除"

    Raises:
        403: 权限不足或尝试删除系统级规则
        404: 白名单不存在时返回
    """
    # 调用 _check_permission 获取 (ok, resp)，供后续业务分支继续处理。
    ok, resp = _check_permission(current_user)
    # 根据 not ok 选择对应业务分支。
    if not ok:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return resp

    # 调用 execute 获取 r，供后续业务分支继续处理。
    r = await db.execute(select(IpWhitelist).where(IpWhitelist.id == whitelist_id, IpWhitelist.deleted_at.is_(None)))
    # 调用 scalar_one_or_none 获取 whitelist，供后续业务分支继续处理。
    whitelist = r.scalar_one_or_none()

    # 根据 not whitelist 选择对应业务分支。
    if not whitelist:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("WHITELIST_NOT_FOUND", 404)

    # 系统级规则不允许通过API删除
    if not whitelist.enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("GLOBAL_RULE_DELETE_DENIED", 403)

    # enterprise_owner只能删除自己企业的规则
    if current_user.is_enterprise_owner() and whitelist.enterprise_id != current_user.enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("WHITELIST_DELETE_DENIED", 403)

    # 准备 whitelist_type，作为当前流程的中间状态或输出数据。
    whitelist_type = whitelist.whitelist_type
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 delete_whitelist 完成当前阶段的外部交互或状态处理。
        await IpWhitelistService.delete_whitelist(db, whitelist_id)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BusinessError as e:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(e.raw_message, e.code)

    # 清除缓存
    from app.core.cache.ip_whitelist_cache import invalidate_whitelist_cache

    # 调用 invalidate_whitelist_cache 完成当前阶段的外部交互或状态处理。
    await invalidate_whitelist_cache(whitelist_type)

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(message_key="WHITELIST_DELETED")
