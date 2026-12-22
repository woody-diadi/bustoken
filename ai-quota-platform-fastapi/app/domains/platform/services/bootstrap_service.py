"""首次启动账号初始化。

账号初始化由 python -m app.bootstrap 执行，使用 MySQL 命名锁保护并发初始化。
该模块只按环境配置初始化系统管理员账号。
"""

# 模块说明：实现 bootstrap_service 的职责、边界和可观察行为。

# 装配 logging 依赖，使 bootstrap_service 使用标准接口完成其职责
import logging

# 装配 re 依赖，使 bootstrap_service 使用标准接口完成其职责
import re

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import insert, select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncConnection

# 装配 generate_password_hash 依赖，使 bootstrap_service 使用标准接口完成其职责
from werkzeug.security import generate_password_hash

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import engine

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import ROLE_ADMIN, User


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)

# 准备 _INIT_LOCK_NAME，作为当前流程的中间状态或输出数据。
_INIT_LOCK_NAME = "tokenplatform:init-users"
# 准备 _INIT_LOCK_TIMEOUT_SECONDS，作为当前流程的中间状态或输出数据。
_INIT_LOCK_TIMEOUT_SECONDS = 30


# 业务意图：应用启动初始化失败。
class BootstrapError(RuntimeError):
    """应用启动初始化失败。"""


# 业务意图：复用系统改密策略,避免初始化账号使用弱密码。
def _validate_password(name: str, password: str) -> None:
    """复用系统改密策略,避免初始化账号使用弱密码。"""
    # 根据 len(password) < 8 选择对应业务分支。
    if len(password) < 8:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BootstrapError(f"{name} 至少需要 8 位")
    # 根据 not re.search('[A-Z]', password) 选择对应业务分支。
    if not re.search(r"[A-Z]", password):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BootstrapError(f"{name} 必须包含大写字母")
    # 根据 not re.search('[a-z]', password) 选择对应业务分支。
    if not re.search(r"[a-z]", password):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BootstrapError(f"{name} 必须包含小写字母")
    # 根据 not re.search('\\d', password) 选择对应业务分支。
    if not re.search(r"\d", password):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BootstrapError(f"{name} 必须包含数字")


# 业务意图：查询是否已有未删除且启用的系统管理员账号。
async def _active_admin_exists(conn: AsyncConnection) -> bool:
    """查询是否已有未删除且启用的系统管理员账号。"""
    # 调用 execute 获取 result，供后续业务分支继续处理。
    result = await conn.execute(
        select(User.id).where(User.role == ROLE_ADMIN, User.is_active.is_(True), User.deleted_at.is_(None)).limit(1)
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result.scalar_one_or_none() is not None


# 业务意图：按环境配置初始化管理员；已有启用管理员时不改名、不重置密码。
async def _ensure_admin(conn: AsyncConnection, username: str | None, password: str | None) -> bool:
    """按环境配置初始化管理员；已有启用管理员时不改名、不重置密码。"""
    # 根据 await _active_admin_exists(conn) 选择对应业务分支。
    if await _active_admin_exists(conn):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 not username or not username.strip() or (not password) 选择对应业务分支。
    if not username or not username.strip() or not password:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BootstrapError("未检测到启用的系统管理员，必须设置 INIT_ADMIN_USERNAME 和 INIT_ADMIN_PASSWORD 后才能启动")
    # 根据 username != username.strip() or len(username) > 50 选择对应业务分支。
    if username != username.strip() or len(username) > 50:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BootstrapError("INIT_ADMIN_USERNAME 必须为 1–50 个字符，且不能包含首尾空白")
    # 调用 _validate_password 完成当前阶段的外部交互或状态处理。
    _validate_password("INIT_ADMIN_PASSWORD", password)

    # 调用 execute 获取 existing，供后续业务分支继续处理。
    existing = await conn.execute(select(User.id, User.role).where(User.username == username).with_for_update())
    # 调用 one_or_none 获取 row，供后续业务分支继续处理。
    row = existing.mappings().one_or_none()
    # 调用 generate_password_hash 获取 password_hash，供后续业务分支继续处理。
    password_hash = generate_password_hash(password)
    # 根据 row 选择对应业务分支。
    if row:
        # 终止 _ensure_admin 此条失败路径，将异常交给调用方决定后续处理
        raise BootstrapError(
            "INIT_ADMIN_USERNAME already exists; bootstrap never resets credentials or reactivates accounts"
        )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await conn.execute(
            insert(User).values(
                username=username,
                password_hash=password_hash,
                role=ROLE_ADMIN,
                enterprise_id=None,
                department_id=None,
                position="系统管理员",
                is_active=True,
            )
        )
    # 调用 info 完成当前阶段的外部交互或状态处理。
    logger.info("已初始化系统管理员账号")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return True


# 业务意图：在多 worker 启动时串行、事务化地初始化账号。
async def initialize_users() -> None:
    """在多 worker 启动时串行、事务化地初始化账号。"""
    # 调用 connect 获取 conn，供后续业务分支继续处理。
    conn = await engine.connect()
    # 准备 lock_acquired，作为当前流程的中间状态或输出数据。
    lock_acquired = False
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 execute 获取 result，供后续业务分支继续处理。
        result = await conn.execute(
            text("SELECT GET_LOCK(:lock_name, :timeout_seconds)"),
            {"lock_name": _INIT_LOCK_NAME, "timeout_seconds": _INIT_LOCK_TIMEOUT_SECONDS},
        )
        # 根据 result.scalar_one_or_none() != 1 选择对应业务分支。
        if result.scalar_one_or_none() != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BootstrapError("无法获取账号初始化锁,请稍后重试启动")
        # 准备 lock_acquired，作为当前流程的中间状态或输出数据。
        lock_acquired = True
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await conn.commit()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with conn.begin():
            # 调用 _ensure_admin 完成当前阶段的外部交互或状态处理。
            await _ensure_admin(conn, settings.INIT_ADMIN_USERNAME, settings.INIT_ADMIN_PASSWORD)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 根据 lock_acquired 选择对应业务分支。
        if lock_acquired:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 execute 完成当前阶段的外部交互或状态处理。
                await conn.execute(text("SELECT RELEASE_LOCK(:lock_name)"), {"lock_name": _INIT_LOCK_NAME})
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await conn.commit()
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception:
                # 调用 exception 完成当前阶段的外部交互或状态处理。
                logger.exception("释放账号初始化锁失败")
        # 调用 close 完成当前阶段的外部交互或状态处理。
        await conn.close()
