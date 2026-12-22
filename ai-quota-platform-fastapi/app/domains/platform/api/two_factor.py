"""Self-service TOTP enrollment and the public second-factor login boundary."""

# 模块说明：实现 two_factor 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 two_factor 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Any 依赖，使 two_factor 使用标准接口完成其职责
from typing import Any

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, Request

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, Field

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# OTP and password failures must contribute to the same source/account observation windows.
from app.core import auth_throttle

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.ip_utils，避免在本模块复制其规则
from app.core.ip_utils import get_client_ip

# Observe existing decisions without recording challenge tokens, OTP values or TOTP state.
from app.core.request_logging import bind_request, request_step

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用共享边界 app.domains.platform.models.token_blacklist，避免在本模块复制其规则
from app.domains.platform.models.token_blacklist import TokenBlacklist

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import two_factor_service as two_factor

# 复用共享边界 app.domains.platform.services.auth_service，避免在本模块复制其规则
from app.domains.platform.services.auth_service import AuthService

# 复用共享边界 app.utils.jwt_utils，避免在本模块复制其规则
from app.utils.jwt_utils import password_fingerprint, verify_token

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import rate_limit_check


# 暴露独立的 2FA 路由，便于把自助绑定、登录挑战和管理操作分开审计。
router = APIRouter(prefix="/2fa", tags=["Two-factor authentication"])


# 业务意图：Require the acting user's current password for sensitive changes.
class PasswordVerification(BaseModel):
    """Require the acting user's current password for sensitive changes."""

    # 限制密码输入长度，避免敏感接口被异常大的请求体消耗资源。
    password: str = Field(min_length=1, max_length=128)


# 业务意图：Preserve leading zeroes and reject non-ASCII or malformed OTP values.
class CodeVerification(BaseModel):
    """Preserve leading zeroes and reject non-ASCII or malformed OTP values."""

    # 保留前导零并只接受六位 ASCII 数字，避免不同编码被当成有效 OTP。
    code: str = Field(pattern=r"^[0-9]{6}$")


# 业务意图：Require both factors before disabling an active binding.
class DisableVerification(PasswordVerification, CodeVerification):
    """Require both factors before disabling an active binding."""


# 业务意图：Carry only the short-lived challenge and authenticator code.
class LoginVerification(CodeVerification):
    """Carry only the short-lived challenge and authenticator code."""

    # 令牌仅承载短时登录挑战，长度上限防止把任意大载荷带入认证流程。
    challenge_token: str = Field(min_length=1, max_length=2048)


# 业务意图：Read the current user's binding state without exposing secret material.
@router.get("/status")
async def two_factor_status(current_user: User = Depends(get_current_user)) -> Any:
    """Read the current user's binding state without exposing secret material."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"enabled": bool(current_user.totp_secret)})


# 业务意图：Recheck the password and prepare a ten-minute Google Authenticator binding.
@router.post("/setup")
async def setup_two_factor(
    body: PasswordVerification,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Recheck the password and prepare a ten-minute Google Authenticator binding."""
    # 在事务中锁定最新用户，保证密码校验、待绑定写入和审计记录原子完成。
    async with transactional_session(db):
        # 锁行避免并发绑定请求覆盖待确认密钥或绕过失败计数。
        user = await two_factor.locked_user(db, current_user.id)
        # 先复核当前密码，防止已登录会话被直接用于高风险安全设置。
        blocked = two_factor.verification_error(user, password=body.password)
        # 密码错误沿用持久化失败计数，并立即终止本次绑定。
        if blocked:
            # 以稳定错误码结束绑定准备，客户端不会得到待绑定材料。
            return error(blocked, 400)
        # 只保存加密待确认密钥；真正启用必须再通过一次 OTP 校验。
        data = await two_factor.start_enrollment(user)
        # 记录安全配置变更，便于后续追踪是谁发起了绑定准备。
        await two_factor.audit_change(db, user, user, "user.2fa.setup")
    # 绑定二维码和密钥属于敏感短期材料，禁止浏览器缓存响应。
    response = success(data=data)
    # 明确禁止中间代理和浏览器持久化二维码或手工密钥。
    response.headers["Cache-Control"] = "no-store"
    # 返回已生成的待确认材料，客户端还必须调用 enable 完成第二步确认。
    return response


# 业务意图：Confirm possession before enabling 2FA and invalidating existing sessions.
@router.post("/enable")
async def enable_two_factor(
    body: CodeVerification,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Confirm possession before enabling 2FA and invalidating existing sessions."""
    # 事务内完成待确认密钥升级、会话版本递增和审计，避免出现半启用状态。
    async with transactional_session(db):
        # 使用锁定快照，保证同一用户不会同时确认两次待绑定密钥。
        user = await two_factor.locked_user(db, current_user.id)
        # 已启用时拒绝重复确认，防止旧二维码被误认为新的绑定流程。
        if user.totp_secret:
            # 重复启用不改变既有密钥，避免旧请求覆盖当前安全设置。
            return error("AUTH_2FA_ALREADY_ENABLED", 409)
        # 待确认窗口过期后不再接受 OTP，避免长期暴露未完成的绑定材料。
        if not user.totp_pending_expires_at or user.totp_pending_expires_at <= two_factor.utc_now():
            # 过期挑战必须重新走 setup，不能延长原有待绑定窗口。
            return error("AUTH_2FA_SETUP_EXPIRED", 400)
        # pending=True 校验待确认密钥，同时不消耗既有绑定的时间步状态。
        blocked = await two_factor.verify_code(user, body.code, pending=True)
        # OTP 错误会推进统一失败锁定策略，不能静默放过。
        if blocked:
            # 统一返回验证错误，不暴露密钥或失败计数的内部细节。
            return error(blocked, 400)
        # 确认后把待绑定密钥提升为正式密钥，并清掉短期材料。
        user.totp_secret = user.totp_pending_secret
        # 准备 user.totp_pending_secret，作为当前流程的中间状态或输出数据。
        user.totp_pending_secret = None
        # 准备 user.totp_pending_expires_at，作为当前流程的中间状态或输出数据。
        user.totp_pending_expires_at = None
        # 版本递增会使已有访问/刷新令牌失效，要求后续登录重新完成 2FA。
        user.auth_version = (user.auth_version or 0) + 1
        # 将启用事件写入审计链，保留安全操作的主体和时间线。
        await two_factor.audit_change(db, user, user, "user.2fa.enable")
    # 告知客户端后续登录需要重新经过第二因素认证。
    return success(data={"enabled": True, "login_required": True})


# 业务意图：Disable one's own binding after password and unused authenticator-code verification.
@router.post("/disable")
async def disable_two_factor(
    body: DisableVerification,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Disable one's own binding after password and unused authenticator-code verification."""
    # 事务内锁定用户并提交失败计数、密钥清理和审计，避免并发绕过验证。
    async with transactional_session(db):
        # 所有验证都基于最新行，防止旧会话覆盖刚发生的安全状态变更。
        user = await two_factor.locked_user(db, current_user.id)
        # 密码是第一道因素；验证失败时会保留失败记录供锁定策略使用。
        blocked = two_factor.verification_error(user, password=body.password)
        # 只有密码通过才校验 OTP，避免无意义地暴露第二因素验证结果。
        if not blocked:
            # 第二因素只在第一因素通过后消费，保持双因素校验顺序。
            blocked = await two_factor.verify_code(user, body.code)
        # 任一因素失败都拒绝解绑，并由服务层统一维护失败计数。
        if blocked:
            # 失败响应保持与绑定接口一致，避免泄露到底是哪一个因素失败。
            return error(blocked, 400)
        # 清除正式/待确认密钥并递增会话版本，立即撤销所有旧认证材料。
        two_factor.clear_binding(user)
        # 解绑同样属于安全敏感操作，必须进入不可抵赖的审计记录。
        await two_factor.audit_change(db, user, user, "user.2fa.disable")
    # 解绑会话已被撤销，客户端需要按普通登录流程重新建立认证状态。
    return success(data={"enabled": False, "login_required": True})


# 业务意图：Redeem a one-time challenge only after fresh account, source and TOTP checks.
@router.post("/verify")
async def verify_two_factor_login(body: LoginVerification, request: Request, db: AsyncSession = Depends(get_db)) -> Any:
    """Redeem a one-time challenge only after fresh account, source and TOTP checks."""
    # 以请求源 IP 做登录挑战限流，先于令牌解析消耗控制认证入口流量。
    bind_request(action="auth.2fa.verify", stage="challenge_validation")
    # 经 get_client_ip 取得 ip，供 verify_two_factor_login 后续步骤使用
    ip = get_client_ip(request)
    # 超出速率窗口时不解析令牌，减少暴力尝试对认证和数据库的压力。
    if not await rate_limit_check(f"totp_login:{ip or 'unknown'}", settings.LOGIN_RATE_LIMIT_PER_MINUTE, 60):
        # 统一返回限流错误，不泄露挑战是否有效。
        return error("COMMON_RATE_LIMITED", 429)
    # 只接受类型为 two_factor 且带 jti/user_id 的短期挑战，不把普通 JWT 当登录凭证。
    payload = verify_token(body.challenge_token, expected_type="two_factor")
    # 缺少关键声明时立即拒绝，避免后续数据库查询使用不完整身份。
    if not payload or not payload.get("jti") or type(payload.get("user_id")) is not int:
        # 对过期、篡改和类型错误挑战使用相同错误响应。
        return error("AUTH_2FA_CHALLENGE_INVALID", 401)
    # 认证兑换必须锁定用户并在同一事务中完成重放检查、消费挑战和建会话。
    async with transactional_session(db):
        # 读取最新用户版本，保证密码或 2FA 状态变更会使旧挑战失效。
        user = await two_factor.locked_user(db, payload["user_id"])
        # 调用 bind_request 完成 verify_two_factor_login 此阶段的边界操作
        bind_request(user_id=user.id, enterprise_id=user.enterprise_id)
        # 同时校验正式密钥、会话版本、密码指纹和黑名单，确保挑战只能兑换一次。
        if (
            not user.totp_secret
            or payload.get("auth_version") != (user.auth_version or 0)
            or payload.get("pwd_fp") != password_fingerprint(user.password_hash)
            or await db.scalar(select(TokenBlacklist.id).where(TokenBlacklist.jti == payload["jti"])) is not None
        ):
            # 所有挑战失效原因统一返回，避免暴露具体的版本、密码或黑名单状态。
            return error("AUTH_2FA_CHALLENGE_INVALID", 401)
        # 在 OTP 前再次执行账号/IP 访问策略，避免绕过普通登录准入控制。
        access_error = await AuthService.get_login_access_error(db, user, ip)
        # 账号或来源不满足准入策略时不进入 OTP 消费阶段。
        if access_error:
            # 返回策略错误但不暴露账户具体敏感状态。
            return error(access_error, 403)
        # Resolve only verified challenge identities; a forged token cannot poison another account's history.
        principal = f"user:{user.id}"
        # 异步调用完成后保留 cooldown，供 verify_two_factor_login 后续步骤使用
        cooldown = await auth_throttle.check_attempt(ip, principal)
        # 根据 cooldown 识别可提前完成的路径，避免继续执行后续步骤
        if cooldown:
            # 将 auth_throttle.cooldown_response、cooldown 交还调用方，作为 verify_two_factor_login 的处理结果
            return auth_throttle.cooldown_response(cooldown)
        # OTP 校验成功后立即推进时间步，防止同一验证码重复使用。
        bind_request(stage="second_factor_validation")
        # 异步调用完成后保留 blocked，供 verify_two_factor_login 后续步骤使用
        blocked = await two_factor.verify_code(user, body.code)
        # Only a verified OTP may consume the challenge or create a session; failures still commit below.
        if not blocked:
            # 调用 request_step 完成 verify_two_factor_login 此阶段的边界操作
            request_step("second_factor_verified")
            # 通过 db.add 维护 verify_two_factor_login 的阶段集合，使后续成员处理基于最新状态
            db.add(
                TokenBlacklist(
                    jti=payload["jti"],
                    user_id=user.id,
                    token_type="two_factor",
                    expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC).replace(tzinfo=None),
                    used_at=two_factor.utc_now(),
                )
            )
            # Issue final credentials inside the same transaction as one-time challenge consumption.
            tokens = await AuthService.create_login_session(db, user)
            # 为 verify_two_factor_login 固定 data 的成员与顺序，后续处理以此集合为边界
            data = {"token": tokens["token"], "refresh_token": tokens["refresh_token"], "user": user.to_dict()}
    # Persist OTP failures before recording shared runtime evidence, including when Redis is overloaded.
    if blocked:
        # 依据 blocked 区分处理路径，保证 verify_two_factor_login 只执行适用分支
        if blocked == "AUTH_2FA_CODE_INVALID":
            # 异步调用完成后保留 cooldown，供 verify_two_factor_login 后续步骤使用
            cooldown = await auth_throttle.record_failure(ip, principal)
            # 根据 cooldown 识别可提前完成的路径，避免继续执行后续步骤
            if cooldown:
                # 将 auth_throttle.cooldown_response、cooldown 交还调用方，作为 verify_two_factor_login 的处理结果
                return auth_throttle.cooldown_response(cooldown)
        # 将 error、blocked 交还调用方，作为 verify_two_factor_login 的处理结果
        return error(blocked, 400)
    # The transaction has committed; completion can now report a created login session.
    bind_request(stage="session")
    # 将 success、data 交还调用方，作为 verify_two_factor_login 的处理结果
    return success(data=data, message_key="COMMON_LOGIN_SUCCESS")
