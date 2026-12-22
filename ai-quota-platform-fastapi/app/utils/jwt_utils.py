"""
============================================
JWT 令牌工具模块
============================================

本模块提供 JWT（JSON Web Token）的完整生命周期管理功能，包括：
    - 令牌生成：基于用户身份信息生成签名的 JWT Token
    - 令牌验证：解码并验证 Token 的签名和有效期
    - 黑名单管理：将退出的 Token 加入黑名单，实现主动失效
    - 过期清理：定期清理已过期的黑名单记录，防止数据库膨胀

JWT 使用 HS256（HMAC-SHA256）算法签名，密钥由配置文件管理。
令牌中包含 jti（唯一标识）、用户信息及过期时间等声明。

使用方式：
    from app.utils.jwt_utils import generate_token, verify_token
    token = generate_token(user_id=1, username='admin', role='admin')
    payload = verify_token(token)
"""

# 模块说明：实现 jwt_utils 的职责、边界和可观察行为。

# 装配 UTC, datetime, timedelta 依赖，使 jwt_utils 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 jwt_utils 使用标准接口完成其职责
import hashlib

# 装配 logging 依赖，使 jwt_utils 使用标准接口完成其职责
import logging

# 装配 Any 依赖，使 jwt_utils 使用标准接口完成其职责
from typing import Any

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt as pyjwt

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用共享边界 app.domains.platform.models.token_blacklist，避免在本模块复制其规则
from app.domains.platform.models.token_blacklist import TokenBlacklist


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)
# 调用 getLogger 获取 cleanup_logger，供后续业务分支继续处理。
cleanup_logger = logging.getLogger("app.scheduled_tasks.jwt_cleanup")


# 业务意图：生成 JWT 访问令牌。
def generate_token(
    user_id: int,
    username: str,
    role: str,
    enterprise_id: int | None = None,
    *,
    auth_version: int = 0,
    token_family: str | None = None,
) -> str:
    """
    生成 JWT 访问令牌。

    使用用户身份信息和系统配置创建签名的 JWT Token，包含以下声明：
        - jti: 令牌唯一标识（UUID hex），用于黑名单校验
        - user_id: 用户 ID，标识令牌所属用户
        - username: 用户名，方便日志追踪
        - role: 用户角色，用于权限校验
        - enterprise_id: 企业 ID，用于多企业数据隔离
        - iat: 签发时间（UTC）
        - exp: 过期时间（UTC），由配置 JWT_ACCESS_TOKEN_EXPIRES 控制
        - type: 令牌类型，固定为 'access'

    参数说明：
        user_id: 用户 ID，整数类型
        username: 用户名，字符串类型
        role: 用户角色编码，字符串类型
        enterprise_id: 企业 ID，可选，整数类型

    返回值：
        str: 编码后的 JWT 字符串，可直接返回给客户端

    签名算法：
        使用 HS256（HMAC-SHA256），密钥来源于 settings.JWT_SECRET_KEY
    """

    # 装配 uuid 依赖，使 generate_token 使用标准接口完成其职责
    import uuid

    # 调用 now 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC)
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "jti": uuid.uuid4().hex,
        "user_id": user_id,
        "username": username,
        "role": role,
        "enterprise_id": enterprise_id,
        "iat": now,
        "exp": now + timedelta(seconds=settings.JWT_ACCESS_TOKEN_EXPIRES),
        "type": "access",
        "family": token_family,
        "auth_version": auth_version,
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return pyjwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")


# 业务意图：对原始 Token 进行 SHA-256 哈希，用于安全存储。
def hash_token(raw_token: str) -> str:
    """
    对原始 Token 进行 SHA-256 哈希，用于安全存储。

    Args:
        raw_token: 原始 JWT 字符串

    Returns:
        str: SHA-256 哈希值（十六进制字符串）
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(raw_token.encode()).hexdigest()


# 业务意图：Return a truncated hash of the stored password hash.
def password_fingerprint(password_hash: str | None) -> str:
    """Return a truncated hash of the stored password hash.

    Binding refresh tokens to this fingerprint invalidates them after a
    password change or a database rebuild that reseeds different hashes.
    """
    # 调用 encode 获取 material，供后续业务分支继续处理。
    material = (password_hash or "").encode("utf-8")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(material).hexdigest()[:16]


# 业务意图：生成访问令牌 + 刷新令牌对，附带家族追踪。
def generate_token_pair(
    user_id: int,
    username: str,
    role: str,
    enterprise_id: int | None = None,
    *,
    token_family: str | None = None,
    password_hash: str | None = None,
    auth_version: int = 0,
) -> dict:
    """
    生成访问令牌 + 刷新令牌对，附带家族追踪。

    生成的刷新令牌包含 family 字段，用于后续的轮换检测和重用识别。

    Args:
        user_id: 用户 ID
        username: 用户名
        role: 用户角色
        enterprise_id: 企业 ID，可选

    Returns:
        dict: 包含 'token'（访问令牌）、'refresh_token'（刷新令牌）、'token_family'（家族 ID）
    """

    # 装配 uuid 依赖，使 generate_token_pair 使用标准接口完成其职责
    import uuid

    family = token_family or uuid.uuid4().hex
    access_token = generate_token(
        user_id, username, role, enterprise_id, auth_version=auth_version, token_family=family
    )
    # 调用 now 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC)
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "jti": uuid.uuid4().hex,
        "user_id": user_id,
        "family": family,
        "pwd_fp": password_fingerprint(password_hash),
        "auth_version": auth_version,
        "iat": now,
        "exp": now + timedelta(days=7),
        "type": "refresh",
    }
    # 调用 encode 获取 refresh_token，供后续业务分支继续处理。
    refresh_token = pyjwt.encode(
        payload,
        settings.refresh_signing_key(),
        algorithm="HS256",
    )

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "token": access_token,
        "refresh_token": refresh_token,
        "token_family": family,
    }


# 业务意图：轮换刷新令牌，带重用检测。
async def rotate_refresh_token(session: AsyncSession, old_refresh_token: str) -> dict | None:
    """
    轮换刷新令牌，带重用检测。

    验证旧刷新令牌后：
    1. 若该令牌已被使用过（重用检测），撤销整个令牌家族
    2. 标记旧令牌为已使用
    3. 生成同家族的新令牌对

    Args:
        session: 异步数据库会话
        old_refresh_token: 旧的刷新令牌字符串

    Returns:
        dict: 成功时返回新令牌对（含 token、refresh_token、token_family），
              失败时返回 None
    """
    # 验证旧刷新令牌
    payload = verify_token(old_refresh_token, expected_type="refresh")
    # 根据 not payload 选择对应业务分支。
    if not payload:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 调用 get 获取 old_jti，供后续业务分支继续处理。
    old_jti = payload.get("jti")
    # 调用 get 获取 family，供后续业务分支继续处理。
    family = payload.get("family")
    # 调用 get 获取 user_id，供后续业务分支继续处理。
    user_id = payload.get("user_id")

    # 根据 not old_jti or not family or (not user_id) 选择对应业务分支。
    if not old_jti or not family or not user_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 校验用户仍存在且可用（先于黑名单写入，避免已删除用户的外键写入崩溃）
    from app.domains.platform.models.user import User

    # 调用 execute 获取 user_result，供后续业务分支继续处理。
    user_result = await session.execute(
        select(User)
        .where(User.id == user_id, User.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = user_result.scalar_one_or_none()
    # 根据 not user or not user.is_active 选择对应业务分支。
    if not user or not user.is_active:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    if payload.get("auth_version") != (user.auth_version or 0):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 调用 get 获取 token_fp，供后续业务分支继续处理。
    token_fp = payload.get("pwd_fp")
    # 调用 password_fingerprint 获取 current_fp，供后续业务分支继续处理。
    current_fp = password_fingerprint(getattr(user, "password_hash", None))
    # 根据 not token_fp or token_fp != current_fp 选择对应业务分支。
    if not token_fp or token_fp != current_fp:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning("[refresh-token] password fingerprint mismatch user_id=%s", user_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 检查该令牌是否已被使用（重用检测）
    old_record = await session.execute(
        select(TokenBlacklist)
        .where(TokenBlacklist.jti.in_([old_jti, f"logout:{family}"]), TokenBlacklist.user_id == user_id)
        .order_by((TokenBlacklist.jti == old_jti).asc())
        .limit(1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 调用 scalar_one_or_none 获取 old_entry，供后续业务分支继续处理。
    old_entry = old_record.scalar_one_or_none()

    # 根据 old_entry and old_entry.used_at 选择对应业务分支。
    if old_entry and old_entry.used_at:
        # 重用检测触发 — 撤销整个家族
        await session.execute(
            update(TokenBlacklist).where(TokenBlacklist.token_family == family).values(used_at=datetime.now(UTC))
        )
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await session.flush()
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning(f"[Token重用检测] 家族 {family} 已全部撤销")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 标记旧令牌为已使用
    if old_entry:
        # 调用 now 获取 old_entry.used_at，供后续业务分支继续处理。
        old_entry.used_at = datetime.now(UTC)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 旧令牌不在黑名单中，添加为已使用记录
        expires_at = datetime.fromtimestamp(payload["exp"], tz=UTC)
        # 调用 TokenBlacklist 获取 new_entry，供后续业务分支继续处理。
        new_entry = TokenBlacklist(
            jti=old_jti,
            user_id=user_id,
            expires_at=expires_at,
            token_type="refresh",
            token_family=family,
            used_at=datetime.now(UTC),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        session.add(new_entry)

    # 生成新令牌对（同家族）
    new_tokens = generate_token_pair(
        user_id=user.id,
        username=user.username,
        role=user.role,
        enterprise_id=user.enterprise_id,
        token_family=family,
        password_hash=getattr(user, "password_hash", None),
        auth_version=user.auth_version or 0,
    )

    # 将新刷新令牌存入黑名单（未使用状态，用于轮换追踪）
    new_refresh_payload = pyjwt.decode(
        new_tokens["refresh_token"],
        settings.refresh_signing_key(),
        algorithms=["HS256"],
    )
    # 调用 TokenBlacklist 获取 new_entry，供后续业务分支继续处理。
    new_entry = TokenBlacklist(
        jti=new_refresh_payload["jti"],
        user_id=user_id,
        expires_at=datetime.fromtimestamp(new_refresh_payload["exp"], tz=UTC),
        token_type="refresh",
        token_family=family,
        used_at=None,  # 尚未使用
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    session.add(new_entry)

    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return new_tokens


# 业务意图：验证 JWT 令牌的有效性。
def verify_token(token: str, expected_type: str = "access") -> dict[str, Any] | None:
    """
    验证 JWT 令牌的有效性。

    解码并验证 Token 的签名、过期时间、类型等，确保令牌未被篡改且仍在有效期内。
    验证失败时记录警告日志并返回 None，不抛出异常。

    参数说明：
        token: JWT 字符串，需验证的访问令牌或刷新令牌
        expected_type: 期望的令牌类型，默认 "access"，传 "refresh" 验证刷新令牌

    返回值：
        Optional[dict]: 验证成功返回 payload 字典（包含用户信息等声明）
                        验证失败返回 None

    异常处理：
        - ExpiredSignatureError: Token 已过期，记录警告日志
        - InvalidTokenError: Token 格式无效或签名不匹配，记录警告日志
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # Use appropriate key based on expected type
        if expected_type == "refresh":
            # 准备 secret_key，作为当前流程的中间状态或输出数据。
            secret_key = settings.refresh_signing_key()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 secret_key，作为当前流程的中间状态或输出数据。
            secret_key = settings.JWT_SECRET_KEY

        # PyJWT 验签成功后返回声明字典，显式标注类型避免 Any 泄漏到返回值。
        payload: dict[str, Any] = pyjwt.decode(
            token,
            secret_key,
            algorithms=["HS256"],
            options={"require": ["jti", "user_id", "iat", "exp", "auth_version"]},
        )
        issued_at = payload["iat"]
        if type(issued_at) is not int or issued_at < settings.AUTH_TOKEN_NOT_BEFORE:
            return None
        version = payload.get("auth_version")
        if type(version) is not int or version < 0:
            return None
        token_type = payload.get("type")
        # 根据 token_type != expected_type 选择对应业务分支。
        if token_type != expected_type:
            # 调用 warning 完成当前阶段的外部交互或状态处理。
            logger.warning(f"[Token类型不匹配] 期望={expected_type}, 实际={token_type}")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return payload
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except pyjwt.ExpiredSignatureError:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning("[Token过期]")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (pyjwt.InvalidTokenError, TypeError, ValueError, OverflowError):
        # PyJWT 的 NumericDate 转换可能对 null/容器/无限值抛出原生异常。
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning("[Token无效]")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：检查指定的令牌是否已被列入黑名单。
async def is_token_blacklisted(session: AsyncSession, jti: str, family: str | None = None) -> bool:
    """
    检查指定的令牌是否已被列入黑名单。

    在用户登出后，其 Token 的 jti 会被加入黑名单数据库表。
    此函数用于在 Token 验证流程中二次校验，确保已登出的 Token 无法继续使用。

    参数说明：
        session: 异步数据库会话，用于执行查询
        jti: 令牌唯一标识（JWT ID），从 Token payload 中提取

    返回值：
        bool: True 表示 Token 已在黑名单中（不可用）
              False 表示 Token 不在黑名单中（可用）
    """
    # 调用 execute 获取 result，供后续业务分支继续处理。
    keys = [jti, f"logout:{family}"] if family else [jti]
    result = await session.execute(select(TokenBlacklist).where(TokenBlacklist.jti.in_(keys)).limit(1))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result.scalar_one_or_none() is not None


# 业务意图：将指定令牌加入黑名单，实现主动失效。
async def add_to_blacklist(session: AsyncSession, jti: str, user_id: int, expires_at: datetime):
    """
    将指定令牌加入黑名单，实现主动失效。

    用户登出或管理员强制下线时，将 Token 的 jti 记录到黑名单表，
    使该 Token 在后续请求中被拒绝，即使其仍在有效期内。

    参数说明：
        session: 异步数据库会话，用于执行插入操作
        jti: 令牌唯一标识（JWT ID）
        user_id: 用户 ID，用于追溯黑名单记录归属
        expires_at: 令牌过期时间，用于后续清理过期记录

    返回值：
        TokenBlacklist: 新创建的黑名单记录对象

    注意：
    """
    # 调用 TokenBlacklist 获取 blacklist_token，供后续业务分支继续处理。
    blacklist_token = TokenBlacklist(jti=jti, user_id=user_id, expires_at=expires_at)
    # 调用 add 完成当前阶段的外部交互或状态处理。
    session.add(blacklist_token)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return blacklist_token


# 业务意图：清理已过期的黑名单令牌记录。
async def cleanup_expired(session: AsyncSession) -> int:
    """
    清理已过期的黑名单令牌记录。

    定期执行清理任务，删除黑名单表中所有已过期的记录，
    防止无效数据长期占用数据库空间，保证查询性能。

    参数说明：
        session: 异步数据库会话，用于执行查询和删除操作

    返回值：
        int: 本次清理操作删除的记录数量

    注意：
    """
    # 调用 now 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC)
    # 调用 execute 获取 result，供后续业务分支继续处理。
    result = await session.execute(select(TokenBlacklist).where(TokenBlacklist.expires_at < now))
    # 调用 all 获取 expired，供后续业务分支继续处理。
    expired = result.scalars().all()
    # 遍历 expired，逐项执行当前集合的处理逻辑。
    for t in expired:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with item_scope("token_blacklist", {"record_id": t.id}):
            # 调用 delete 完成当前阶段的外部交互或状态处理。
            await session.delete(t)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(expired)


# 业务意图：启动 Token 黑名单清理定时任务。
async def start_token_cleanup():
    """
    启动 Token 黑名单清理定时任务。

    每小时清理一次过期的 Token 黑名单记录，防止数据库膨胀。
    该任务在应用启动时创建，在应用关闭时取消。
    """

    # 装配 asyncio 依赖，使 start_token_cleanup 使用标准接口完成其职责
    import asyncio

    # 持续处理当前状态，直到业务退出条件成立。
    while True:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 run_token_cleanup_pass 完成当前阶段的外部交互或状态处理。
            await run_token_cleanup_pass()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 调用 exception 完成当前阶段的外部交互或状态处理。
            cleanup_logger.exception("[Token清理] 清理任务异常")
        # 每小时执行一次
        await asyncio.sleep(settings.TOKEN_CLEANUP_INTERVAL_SECONDS)


# 业务意图：Run one idempotent expired-token cleanup transaction.
async def run_token_cleanup_pass() -> int:
    """Run one idempotent expired-token cleanup transaction."""

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import async_session

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, transactional_session(session):
        # 调用 cleanup_expired 获取 deleted_count，供后续业务分支继续处理。
        deleted_count = await cleanup_expired(session)
    # 根据 deleted_count > 0 选择对应业务分支。
    if deleted_count > 0:
        # 调用 info 完成当前阶段的外部交互或状态处理。
        cleanup_logger.info("[Token清理] 已清理 %d 条过期记录", deleted_count)

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(succeeded=deleted_count)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return deleted_count
