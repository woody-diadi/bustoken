"""Google Authenticator compatible TOTP, encrypted enrollment and session challenges."""

# 模块说明：实现 two_factor_service 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 base64 依赖，使 two_factor_service 使用标准接口完成其职责
import base64

# 装配 UTC, datetime, timedelta 依赖，使 two_factor_service 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 io 依赖，使 two_factor_service 使用标准接口完成其职责
import io

# 装配 json 依赖，使 two_factor_service 使用标准接口完成其职责
import json

# 装配 secrets 依赖，使 two_factor_service 使用标准接口完成其职责
import secrets

# 装配 time 依赖，使 two_factor_service 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 two_factor_service 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 two_factor_service 使用标准接口完成其职责
import uuid

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives import hashes

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.twofactor import InvalidToken

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.twofactor.totp import TOTP

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt

# 装配 qrcode 依赖，使 two_factor_service 使用标准接口完成其职责
import qrcode
from qrcode.image.pure import PyPNGImage

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.exceptions，避免在本模块复制其规则
from app.core.exceptions import BusinessError

# 复用共享边界 app.domains.credentials.envelope，避免在本模块复制其规则
from app.domains.credentials.envelope import EnvelopeContext, SecretEnvelope, SecretEnvelopeService

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import _credential_key_provider

# 复用共享边界 app.utils.jwt_utils，避免在本模块复制其规则
from app.utils.jwt_utils import password_fingerprint


# 登录挑战只在短窗口内有效，过期后必须重新完成账号和第二因素校验。
CHALLENGE_SECONDS = 300
# 待绑定密钥只保留十分钟，降低二维码或手工密钥泄露后的可利用时间。
ENROLLMENT_SECONDS = 600


# 业务意图：Return naive UTC for persisted timestamps.
def utc_now() -> datetime:
    """Return naive UTC for persisted timestamps."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return datetime.now(UTC).replace(tzinfo=None)


# 业务意图：Bind ciphertext to a stable user identity, independent of department transfers.
def secret_context(user_id: int) -> EnvelopeContext:
    """Bind ciphertext to a stable user identity, independent of department transfers."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return EnvelopeContext("system", None, user_id, "user_totp", "authentication")


# 业务意图：Encrypt TOTP material with the existing credential key provider.
async def encrypt_secret(user_id: int, secret: bytes) -> str:
    """Encrypt TOTP material with the existing credential key provider."""
    # 调用 encrypt 获取 envelope，供后续业务分支继续处理。
    envelope = await SecretEnvelopeService(_credential_key_provider()).encrypt(secret, secret_context(user_id))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(envelope.to_dict())


# 业务意图：Authenticate the persisted envelope and return its secret for local verification.
async def decrypt_secret(user_id: int, encrypted: str) -> bytes:
    """Authenticate the persisted envelope and return its secret for local verification."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await SecretEnvelopeService(_credential_key_provider()).decrypt(
        SecretEnvelope.from_dict(json.loads(encrypted)), secret_context(user_id)
    )


# 业务意图：Accept six ASCII digits within one time step, rejecting previously used codes.
def matching_step(secret: bytes, code: str, last_step: int | None, *, timestamp: float | None = None) -> int | None:
    """Accept six ASCII digits within one time step, rejecting previously used codes."""
    # 先拒绝格式异常输入，避免把 Unicode 数字或非六位内容送入 TOTP 验证器。
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        # 格式不合法时按无匹配处理，由上层统一增加失败次数。
        return None
    # 以 30 秒时间步计算当前窗口，并允许服务端时钟轻微漂移。
    current_step = int(time.time() if timestamp is None else timestamp) // 30
    # 使用与 Google Authenticator 兼容的六位 SHA-1 TOTP 参数。
    verifier = TOTP(secret, 6, hashes.SHA1(), 30)
    # 依次检查当前、前一和后一时间步，同时由 last_step 防止验证码重放。
    for step in (current_step, current_step - 1, current_step + 1):
        # 已使用过的时间步和负数时间步都不能再次授权。
        if step < 0 or (last_step is not None and step <= last_step):
            # 已过期或已消费的时间步不能参与验证，继续尝试其他允许窗口。
            continue
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 验证器只负责确认 OTP；成功后由调用方持久化本次时间步。
            verifier.verify(code.encode("ascii"), step * 30)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except InvalidToken:
            # 当前窗口不匹配时继续检查相邻时间步，不把库异常暴露给调用方。
            continue
        # 返回首次匹配的时间步，后续事务会把它作为防重放水位写回用户行。
        return step
    # 所有允许的窗口均不匹配时返回失败，让上层增加失败次数而不泄露细节。
    return None


# 业务意图：Issue a short-lived second-factor token that cannot authorize API access or refresh.
def login_challenge(user: User) -> dict[str, Any]:
    """Issue a short-lived second-factor token that cannot authorize API access or refresh."""
    # 使用带时区的签发时间，避免挑战在不同机器时区下提前或延后过期。
    now = datetime.now(UTC)
    # 把 jti、认证版本和密码指纹绑定到挑战，密码或安全设置变化即可使其失效。
    token = jwt.encode(
        {
            "jti": uuid.uuid4().hex,
            "type": "two_factor",
            "user_id": user.id,
            "auth_version": user.auth_version or 0,
            "pwd_fp": password_fingerprint(user.password_hash),
            "iat": now,
            "exp": now + timedelta(seconds=CHALLENGE_SECONDS),
        },
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    # 只返回短期挑战，不把它误当作普通访问令牌或刷新令牌。
    return {"two_factor_required": True, "challenge_token": token, "expires_in": CHALLENGE_SECONDS}


# 业务意图：Serialize verification, enrollment and reset with a fresh locking database read.
async def locked_user(db: AsyncSession, user_id: int) -> User:
    """Serialize verification, enrollment and reset with a fresh locking database read."""
    # 使用行锁和 populate_existing 获取最新快照，串行化绑定、验证和解绑操作。
    user = await db.scalar(
        select(User)
        .where(User.id == user_id, User.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # 删除状态的用户不能继续参与认证流程，避免残留密钥被重新利用。
    if user is None:
        # 删除或不存在的用户不应进入任何二因素认证流程。
        raise BusinessError("USER_NOT_FOUND", 404)
    # 返回带行锁的最新用户实体，调用方必须在当前事务内完成后续状态变更。
    return user


# 业务意图：Apply a persistent retry limit; callers commit failures instead of rolling them back.
def verification_error(user: User, *, password: str | None = None) -> str | None:
    """Apply a persistent retry limit; callers commit failures instead of rolling them back."""
    # 锁定窗口内不再尝试密码或 OTP，避免攻击者通过高频请求延长计算压力。
    if user.totp_locked_until and user.totp_locked_until > utc_now():
        # 统一返回锁定错误，避免通过响应差异推断剩余锁定时间。
        return "AUTH_2FA_LOCKED"
    # 锁定窗口结束后清零失败状态，下一次错误从新的周期开始累计。
    if user.totp_locked_until:
        # 准备 user.totp_failed_attempts，作为当前流程的中间状态或输出数据。
        user.totp_failed_attempts = 0
        # 准备 user.totp_locked_until，作为当前流程的中间状态或输出数据。
        user.totp_locked_until = None
    # 绑定/解绑等敏感操作必须重新验证密码，失败计数写在同一用户事务中。
    if password is not None and not user.check_password(password):
        # 失败写入用户行后由上层事务提交，防止回滚吞掉暴力尝试证据。
        record_failure(user)
        # 不区分密码不存在、错误或用户状态异常，统一使用认证失败码。
        return "AUTH_2FA_PASSWORD_INVALID"
    # None 表示当前密码/锁定状态允许继续进入 OTP 阶段。
    return None


# 业务意图：Lock second-factor operations for thirty minutes after five failed attempts.
def record_failure(user: User) -> None:
    """Lock second-factor operations for thirty minutes after five failed attempts."""
    # 失败次数持久化在用户记录中，使并发请求共享同一套锁定阈值。
    user.totp_failed_attempts = (user.totp_failed_attempts or 0) + 1
    # 五次失败后锁定三十分钟，抑制暴力猜测而不泄露具体失败原因。
    if user.totp_failed_attempts >= 5:
        # 准备 user.totp_locked_until，作为当前流程的中间状态或输出数据。
        user.totp_locked_until = utc_now() + timedelta(minutes=30)


# 业务意图：Check an unused code and update the locked user's replay/failure state.
async def verify_code(user: User, code: str, *, pending: bool = False) -> str | None:
    """Check an unused code and update the locked user's replay/failure state."""
    # 先复用锁定策略，保证密码和 OTP 的失败处理保持一致。
    blocked = verification_error(user)
    # 锁定或密码策略阻断时不解密密钥，减少无谓的敏感操作。
    if blocked:
        # 把内部策略结果转换成稳定的接口错误码。
        return blocked
    # pending 流程读取待确认密钥，正式登录读取已启用密钥。
    encrypted = user.totp_pending_secret if pending else user.totp_secret
    # 没有对应密钥说明用户尚未完成绑定，不能把请求当作普通失败重试。
    if not encrypted:
        # 使用明确状态码让绑定流程和登录流程选择正确的下一步。
        return "AUTH_2FA_NOT_ENABLED"
    # 先验证密钥信封的完整性和用户绑定关系，再在本地执行 TOTP 校验。
    secret = await decrypt_secret(user.id, encrypted)
    # 把上次成功时间步传入验证器，阻止同一 OTP 在窗口内重放。
    step = matching_step(secret, code, None if pending else user.totp_last_used_step)
    # 未匹配的 OTP 只增加失败次数，不改变正式密钥或消费挑战。
    if step is None:
        # 失败记录与最终错误码保持同一事务边界。
        record_failure(user)
        # 对格式错误、过期和错误密钥统一返回，避免暴露验证细节。
        return "AUTH_2FA_CODE_INVALID"
    # 仅正式绑定/登录推进重放水位；待确认流程不会污染现有正式绑定状态。
    user.totp_last_used_step = step
    # 成功验证后清除连续失败状态，恢复正常认证窗口。
    user.totp_failed_attempts = 0
    # 准备 user.totp_locked_until，作为当前流程的中间状态或输出数据。
    user.totp_locked_until = None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：Return a locally generated QR image and manual key; enable only after confirmation.
async def start_enrollment(user: User) -> dict[str, Any]:
    """Return a locally generated QR image and manual key; enable only after confirmation."""
    # 已绑定用户不能重新覆盖正式密钥，避免误操作替换认证因子。
    if user.totp_secret:
        # 现有正式绑定必须显式走解绑流程，避免用户无意替换设备密钥。
        raise BusinessError("AUTH_2FA_ALREADY_ENABLED", 409)
    # 在服务端生成随机密钥，不接受客户端提供的可预测值。
    secret = secrets.token_bytes(20)
    # 密钥只以加密信封形式持久化，直到用户完成第二步确认。
    user.totp_pending_secret = await encrypt_secret(user.id, secret)
    # 设置短期过期时间，过期后二维码必须重新生成。
    user.totp_pending_expires_at = utc_now() + timedelta(seconds=ENROLLMENT_SECONDS)
    # 使用标准 otpauth URI 让常见验证器生成同一套时间步配置。
    uri = TOTP(secret, 6, hashes.SHA1(), 30).get_provisioning_uri(user.username, "Bustoken")
    # 调用 BytesIO 获取 output，供后续业务分支继续处理。
    output = io.BytesIO()
    # 二维码在内存中生成，避免把原始密钥写入临时文件。
    qrcode.make(uri, image_factory=PyPNGImage).save(output)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "secret": base64.b32encode(secret).decode("ascii"),
        "qr_code": "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii"),
        "expires_in": ENROLLMENT_SECONDS,
    }


# 业务意图：Erase both bindings and invalidate every preexisting access/refresh/challenge token.
def clear_binding(user: User) -> None:
    """Erase both bindings and invalidate every preexisting access/refresh/challenge token."""
    # 清理正式和待确认密钥，确保解绑后不能继续使用旧设备认证。
    user.totp_secret = None
    # 准备 user.totp_pending_secret，作为当前流程的中间状态或输出数据。
    user.totp_pending_secret = None
    # 准备 user.totp_pending_expires_at，作为当前流程的中间状态或输出数据。
    user.totp_pending_expires_at = None
    # 准备 user.totp_last_used_step，作为当前流程的中间状态或输出数据。
    user.totp_last_used_step = None
    # 准备 user.totp_failed_attempts，作为当前流程的中间状态或输出数据。
    user.totp_failed_attempts = 0
    # 准备 user.totp_locked_until，作为当前流程的中间状态或输出数据。
    user.totp_locked_until = None
    # 递增认证版本，让已签发的访问、刷新和登录挑战全部失效。
    user.auth_version = (user.auth_version or 0) + 1


# 业务意图：Allow platform admins, same-enterprise superiors and same-department employee managers.
def can_reset_two_factor(actor: User, target: User) -> bool:
    """Allow platform admins, same-enterprise superiors and same-department employee managers."""
    # 根据 actor.is_admin() 选择对应业务分支。
    if actor.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 根据 actor.id == target.id or not actor.enterprise_id or actor.enterprise_id != target… 选择对应业务分支。
    if actor.id == target.id or not actor.enterprise_id or actor.enterprise_id != target.enterprise_id:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 target.is_admin() or target.is_enterprise_owner() 选择对应业务分支。
    if target.is_admin() or target.is_enterprise_owner():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return False
    # 根据 actor.is_enterprise_owner() 选择对应业务分支。
    if actor.is_enterprise_owner():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return bool(
        actor.is_department_admin()
        and target.is_employee()
        and actor.department_id
        and actor.department_id == target.department_id
    )


# 业务意图：Record identity and action without passwords, QR images, secrets or OTPs.
async def audit_change(db: AsyncSession, actor: User, target: User, action: str) -> None:
    """Record identity and action without passwords, QR images, secrets or OTPs."""
    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=actor.id,
        action=action,
        target_type="user",
        target_id=target.id,
        enterprise_id=target.enterprise_id,
        detail={"username": target.username},
    )
