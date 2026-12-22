"""
认证服务模块.

该模块提供用户认证相关的写操作，包括登录记录、密码重置、令牌管理等功能。
所有方法均使用 @transactional 装饰器确保数据库事务一致性。

主要功能:
    - 记录登录成功/失败状态
    - 密码修改和重置
    - 登录锁定管理
    - 刷新令牌轮换和黑名单管理

使用方式:
    from app.domains.platform.services.auth_service import AuthService
    await AuthService.record_login_success(db, user)
"""

# 模块说明：实现 auth_service 的职责、边界和可观察行为。

# 装配 UTC, datetime, timedelta 依赖，使 auth_service 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 logging 依赖，使 auth_service 使用标准接口完成其职责
import logging

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional

# 复用共享边界 app.domains.platform.models.token_blacklist，避免在本模块复制其规则
from app.domains.platform.models.token_blacklist import TokenBlacklist

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger(__name__)


# 业务意图：认证相关写操作服务.
class AuthService:
    """认证相关写操作服务.

    提供用户认证的核心业务逻辑，包括登录状态记录、密码管理、
    令牌黑名单管理等功能。所有方法均为静态方法，便于统一调用。

    Attributes:
        无实例属性，所有方法均为静态方法
    """

    # 业务意图：记录用户登录成功状态.
    @staticmethod
    @transactional
    async def record_login_success(db: AsyncSession, user: User) -> None:
        """记录用户登录成功状态.

        重置用户的失败登录次数和锁定状态，更新最后登录时间。
        在用户成功登录后调用此方法。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user: 登录成功的用户对象

        Returns:
            无返回值
        """
        # 准备 user.failed_login_attempts，作为当前流程的中间状态或输出数据。
        user.failed_login_attempts = 0
        # 准备 user.locked_until，作为当前流程的中间状态或输出数据。
        user.locked_until = None
        # 调用 replace 获取 user.last_login_at，供后续业务分支继续处理。
        user.last_login_at = datetime.now(UTC).replace(tzinfo=None)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()

    # 业务意图：Return a stable error key when a local user may not start a session.
    @staticmethod
    async def get_login_access_error(db: AsyncSession, user: User, ip_address: str | None) -> str | None:
        """Return a stable error key when a local user may not start a session."""
        # 根据 not user.is_active or user.is_locked() 选择对应业务分支。
        if not user.is_active or user.is_locked():
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "AUTH_LOGIN_FAILED"

        # 根据 user.enterprise_id is not None 选择对应业务分支。
        if user.enterprise_id is not None:
            # 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
            from app.domains.platform.models.enterprise import Enterprise

            # 调用 get 获取 enterprise，供后续业务分支继续处理。
            enterprise = await db.get(Enterprise, user.enterprise_id)
            # 根据 enterprise is None or not enterprise.is_active 选择对应业务分支。
            if enterprise is None or not enterprise.is_active:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return "ENTERPRISE_DISABLED"

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await AuthService.get_management_ip_access_error(db, user, ip_address)

    # 业务意图：统一后台来源策略：管理员使用系统规则，企业用户优先企业规则并回退系统。
    @staticmethod
    async def get_management_ip_access_error(db: AsyncSession, user: User, ip_address: str | None) -> str | None:
        """统一后台来源策略：管理员使用系统规则，企业用户优先企业规则并回退系统。

        密码/SSO 登录、票据兑换、刷新和管理请求共用；无来源也交给生效规则判断。
        返回稳定错误码，不签发令牌、不修改用户或刷新令牌状态。
        """

        # 复用共享边界 app.domains.platform.services.security_service，避免在本模块复制其规则
        from app.domains.platform.services.security_service import SecurityService

        # 调用 check_ip_whitelist 获取 ip_check，供后续业务分支继续处理。
        ip_check = await SecurityService.check_ip_whitelist(
            session=db,
            whitelist_type="admin_login",
            ip_address=ip_address or "",
            enterprise_id=None if user.is_admin() else user.enterprise_id,
        )
        # 根据 not ip_check['passed'] 选择对应业务分支。
        if not ip_check["passed"]:
            # 调用 warning 完成当前阶段的外部交互或状态处理。
            logger.warning(
                "[后台IP白名单拦截] user_id=%s source=%s reason=%s",
                user.id,
                ip_address,
                ip_check.get("error_code", "IP_NOT_IN_WHITELIST"),
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return "AUTH_IP_RESTRICTED"
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：Issue a platform token pair and persist refresh-token rotation state.
    @staticmethod
    @transactional
    async def create_login_session(db: AsyncSession, user: User) -> dict:
        """Issue a platform token pair and persist refresh-token rotation state."""

        # 依赖 jwt 的正式接口处理登录令牌的签名和载荷
        import jwt as pyjwt

        # 复用共享边界 app.core.config，避免在本模块复制其规则
        from app.core.config import settings

        # 复用共享边界 app.utils.jwt_utils，避免在本模块复制其规则
        from app.utils.jwt_utils import generate_token_pair

        # 调用 generate_token_pair 获取 tokens，供后续业务分支继续处理。
        tokens = generate_token_pair(
            user_id=user.id,
            username=user.username,
            role=user.role,
            enterprise_id=user.enterprise_id,
            password_hash=user.password_hash,
            auth_version=user.auth_version or 0,
        )
        # 调用 decode 获取 refresh_payload，供后续业务分支继续处理。
        refresh_payload = pyjwt.decode(
            tokens["refresh_token"],
            settings.refresh_signing_key(),
            algorithms=["HS256"],
        )
        # 准备 user.failed_login_attempts，作为当前流程的中间状态或输出数据。
        user.failed_login_attempts = 0
        # 准备 user.locked_until，作为当前流程的中间状态或输出数据。
        user.locked_until = None
        # 调用 replace 获取 user.last_login_at，供后续业务分支继续处理。
        user.last_login_at = datetime.now(UTC).replace(tzinfo=None)
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(
            TokenBlacklist(
                jti=refresh_payload["jti"],
                user_id=user.id,
                expires_at=datetime.fromtimestamp(refresh_payload["exp"], tz=UTC),
                token_type="refresh",
                token_family=tokens["token_family"],
                used_at=None,
            )
        )
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tokens

    # 业务意图：记录用户登录失败状态.
    @staticmethod
    @transactional
    async def record_login_failure(db: AsyncSession, user: User, max_attempts: int = 5) -> dict:
        """记录用户登录失败状态.

        增加用户的失败登录次数，当失败次数达到阈值时自动锁定账号30分钟。
        在用户登录失败后调用此方法。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user: 登录失败的用户对象
            max_attempts: 最大失败尝试次数，默认为5次

        Returns:
            dict: 包含以下字段的字典:
                - failed_count (int): 当前失败登录次数
                - locked (bool): 是否已锁定账号
        """
        # 准备 user.failed_login_attempts，作为当前流程的中间状态或输出数据。
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        # 根据 user.failed_login_attempts >= max_attempts 选择对应业务分支。
        if user.failed_login_attempts >= max_attempts:
            # 准备 user.locked_until，作为当前流程的中间状态或输出数据。
            user.locked_until = datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=30)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"failed_count": user.failed_login_attempts, "locked": user.failed_login_attempts >= max_attempts}

    # 业务意图：修改用户密码.
    @staticmethod
    @transactional
    async def change_password(db: AsyncSession, user: User, new_password: str) -> None:
        """修改用户密码.

        使用 werkzeug 的密码哈希函数对新密码进行哈希处理，
        并更新用户的密码哈希值。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user: 需要修改密码的用户对象
            new_password: 用户设置的新密码（明文）

        Returns:
            无返回值
        """
        # 锁定最新认证版本，避免并发改密覆盖版本或继续使用已撤销的认证快照。
        expected_version = user.auth_version or 0
        # 异步调用完成后保留 locked_user，供 change_password 后续步骤使用
        locked_user = await db.scalar(
            select(User)
            .where(User.id == user.id, User.deleted_at.is_(None))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        # 在哈希和版本写入前拒绝已删除用户及并发失效的会话。
        if locked_user is None or (locked_user.auth_version or 0) != expected_version:
            # 终止 change_password 此条失败路径，将异常交给调用方决定后续处理
            raise BusinessError("AUTH_TOKEN_INVALID", 401)
        # 密码与认证版本原子提交；所有旧 access、refresh、2FA 挑战和 SSO ticket 随之失效。
        locked_user.set_password(new_password)
        # 保存 locked_user.auth_version 的阶段状态，供 change_password 后续判断与输出复用
        locked_user.auth_version = expected_version + 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()

    # 业务意图：修改用户密码并撤销所有有效令牌.
    @staticmethod
    @transactional
    async def change_password_and_revoke_tokens(
        db: AsyncSession, user: User, new_password: str, access_payload: dict | None = None
    ) -> None:
        """修改用户密码并撤销所有有效令牌.

        修改密码后，将用户所有未过期的刷新令牌标记为已使用，
        并可选地将当前访问令牌加入黑名单。用于密码修改后的安全强制登出。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user: 需要修改密码的用户对象
            new_password: 用户设置的新密码（明文）
            access_payload: 当前访问令牌的载荷信息（可选），包含 jti 和 exp 字段

        Returns:
            无返回值
        """
        # 复用带行锁的改密边界；嵌套事务将版本更新与下方令牌撤销一起提交。
        await AuthService.change_password(db, user, new_password)
        # 调用 now 获取 now，供后续业务分支继续处理。
        now = datetime.now(UTC)
        # 将所有未过期的刷新令牌标记为已使用
        result = await db.execute(
            select(TokenBlacklist).where(
                TokenBlacklist.user_id == user.id,
                TokenBlacklist.expires_at > now,
            )
        )
        # 遍历 result.scalars().all()，逐项执行当前集合的处理逻辑。
        for entry in result.scalars().all():
            # 准备 entry.used_at，作为当前流程的中间状态或输出数据。
            entry.used_at = now
        # 将当前访问令牌加入黑名单
        if access_payload:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(
                TokenBlacklist(
                    jti=access_payload["jti"],
                    user_id=user.id,
                    expires_at=datetime.fromtimestamp(access_payload["exp"], tz=UTC),
                    token_type="access",
                    used_at=now,
                )
            )
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()

    # 业务意图：重置用户登录锁定状态.
    @staticmethod
    @transactional
    async def reset_lock(db: AsyncSession, user_id: int) -> dict:
        """重置用户登录锁定状态.

        将指定用户的失败登录次数重置为0，并清除锁定到期时间。
        仅管理员可调用此方法。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user_id: 需要重置锁定的用户ID

        Returns:
            dict: 包含以下字段的字典:
                - user_id (int): 用户ID
                - reset (bool): 是否重置成功

        Raises:
            BusinessError: 当用户不存在时抛出，错误码为404
        """
        # 调用 execute 获取 r，供后续业务分支继续处理。
        r = await db.execute(select(User).where(User.id == user_id))
        # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
        user = r.scalar_one_or_none()
        # 根据 not user 选择对应业务分支。
        if not user:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BusinessError("USER_NOT_FOUND", 404)
        # 准备 user.failed_login_attempts，作为当前流程的中间状态或输出数据。
        user.failed_login_attempts = 0
        # 准备 user.locked_until，作为当前流程的中间状态或输出数据。
        user.locked_until = None
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"user_id": user_id, "reset": True}

    # 业务意图：用户登出，将令牌加入黑名单.
    @staticmethod
    @transactional
    async def logout(db: AsyncSession, jti: str, expires_at, user_id: int) -> None:
        """用户登出，将令牌加入黑名单.

        将指定的访问令牌加入黑名单，使其立即失效。
        在用户主动登出或管理员强制下线时调用。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            jti: 令牌唯一标识（JWT ID）
            expires_at: 令牌过期时间
            user_id: 用户ID

        Returns:
            无返回值
        """
        # 调用 TokenBlacklist 获取 token，供后续业务分支继续处理。
        token = TokenBlacklist(jti=jti, expires_at=expires_at, user_id=user_id)
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(token)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()

    # 业务意图：记录登录成功并存储刷新令牌.
    @staticmethod
    @transactional
    async def record_login_success_with_refresh_token(
        db: AsyncSession, user: User, *, jti: str, expires_at, token_family: str
    ) -> None:
        """记录登录成功并存储刷新令牌.

        在用户登录成功后调用，同时重置用户登录状态和存储刷新令牌。
        刷新令牌用于后续的令牌轮换机制。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            user: 登录成功的用户对象
            jti: 刷新令牌的唯一标识（JWT ID）
            expires_at: 刷新令牌的过期时间
            token_family: 令牌家族标识，用于轮换检测

        Returns:
            无返回值
        """
        # 准备 user.failed_login_attempts，作为当前流程的中间状态或输出数据。
        user.failed_login_attempts = 0
        # 准备 user.locked_until，作为当前流程的中间状态或输出数据。
        user.locked_until = None
        # 调用 replace 获取 user.last_login_at，供后续业务分支继续处理。
        user.last_login_at = datetime.now(UTC).replace(tzinfo=None)
        # 调用 TokenBlacklist 获取 entry，供后续业务分支继续处理。
        entry = TokenBlacklist(
            jti=jti,
            user_id=user.id,
            expires_at=expires_at,
            token_type="refresh",
            token_family=token_family,
            used_at=None,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(entry)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()

    # 业务意图：添加刷新令牌到黑名单追踪表.
    @staticmethod
    @transactional
    async def add_refresh_token(db: AsyncSession, *, jti: str, user_id: int, expires_at, token_family: str) -> None:
        """添加刷新令牌到黑名单追踪表.

        将新生成的刷新令牌记录到黑名单表中，用于后续的轮换检测。
        初始状态为未使用（used_at=None）。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            jti: 刷新令牌的唯一标识（JWT ID）
            user_id: 用户ID
            expires_at: 刷新令牌的过期时间
            token_family: 令牌家族标识，用于轮换检测

        Returns:
            无返回值
        """
        # 调用 TokenBlacklist 获取 entry，供后续业务分支继续处理。
        entry = TokenBlacklist(
            jti=jti,
            user_id=user_id,
            expires_at=expires_at,
            token_type="refresh",
            token_family=token_family,
            used_at=None,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(entry)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()

    # 业务意图：轮换刷新令牌.
    @staticmethod
    @transactional
    async def rotate_refresh_token(db: AsyncSession, refresh_token: str) -> dict | None:
        """轮换刷新令牌.

        验证旧刷新令牌后生成新的令牌对，实现令牌轮换。
        如果检测到令牌重用，将撤销整个令牌家族。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            refresh_token: 旧的刷新令牌字符串

        Returns:
            Optional[dict]: 成功时返回新令牌对（含 token、refresh_token、token_family），
                           失败时返回 None
        """

        # 复用共享边界 app.utils.jwt_utils，避免在本模块复制其规则
        from app.utils.jwt_utils import rotate_refresh_token

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await rotate_refresh_token(db, refresh_token)

    @staticmethod
    @transactional
    async def revoke_session(db: AsyncSession, *, user_id: int, access: dict) -> None:
        """Serialize with rotation and revoke the current login, including a concurrent refresh."""
        from app.core.config import settings

        await db.execute(select(User.id).where(User.id == user_id).with_for_update())
        family = access.get("family")
        now = datetime.now(UTC)
        expiry = datetime.fromtimestamp(access["exp"], tz=UTC)
        if family:
            await db.execute(
                update(TokenBlacklist)
                .where(
                    TokenBlacklist.user_id == user_id,
                    TokenBlacklist.token_family == family,
                    TokenBlacklist.token_type == "refresh",
                    TokenBlacklist.used_at.is_(None),
                )
                .values(used_at=now)
            )
            expiry = max(expiry, now + timedelta(days=7), now + timedelta(seconds=settings.JWT_ACCESS_TOKEN_EXPIRES))
        await AuthService.add_logout_token(
            db,
            user_id=user_id,
            jti=f"logout:{family}" if family else access["jti"],
            expires_at=expiry,
            token_family=family or "",
            used_at=now,
        )

    # 业务意图：添加登出令牌到黑名单.
    @staticmethod
    @transactional
    async def add_logout_token(
        db: AsyncSession,
        *,
        jti: str,
        user_id: int,
        expires_at,
        token_type: str = "access",
        token_family: str = "",
        used_at=None,
    ) -> None:
        """添加登出令牌到黑名单.

        在用户登出时将令牌加入黑名单，使其立即失效。
        支持添加访问令牌和刷新令牌。
        如果JTI已存在（幂等操作），则更新used_at时间。

        Args:
            db: 异步数据库会话，用于执行数据库操作
            jti: 令牌的唯一标识（JWT ID）
            user_id: 用户ID
            expires_at: 令牌的过期时间
            token_type: 令牌类型，可选值为 "access" 或 "refresh"，默认为 "access"
            token_family: 令牌家族标识，用于刷新令牌的轮换检测，默认为空字符串
            used_at: 令牌使用时间，用于刷新令牌的轮换检测，默认为 None

        Returns:
            无返回值
        """

        # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
        from sqlalchemy import select

        # 检查JTI是否已存在（幂等处理）
        existing = await db.execute(select(TokenBlacklist).where(TokenBlacklist.jti == jti).with_for_update())
        # 调用 scalar_one_or_none 获取 existing_entry，供后续业务分支继续处理。
        existing_entry = existing.scalar_one_or_none()

        # 根据 existing_entry 选择对应业务分支。
        if existing_entry:
            # 已存在则更新used_at时间
            if used_at:
                # 准备 existing_entry.used_at，作为当前流程的中间状态或输出数据。
                existing_entry.used_at = used_at
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 不存在则创建新记录
            entry = TokenBlacklist(
                jti=jti,
                user_id=user_id,
                expires_at=expires_at,
                token_type=token_type,
                token_family=token_family,
                used_at=used_at,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(entry)

        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
