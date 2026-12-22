"""Local password and JWT authentication for the domain application surface.

本地口令与员工 SSO 的认证 HTTP 接口。

SSO 用 Redis 保存一次性 state（TTL 600 秒）和 ticket（TTL 60 秒）。
回调成功后固定 303 跳到 `FRONTEND_URL/login?sso_ticket=...`，
不接受客户端传入的 redirect_uri，因此没有多域名重定向白名单。
登录/刷新/回调等公开接口不进入 `function.*` 权限目录。
"""

# 模块说明：实现 auth 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 auth 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 json 依赖，使 auth 使用标准接口完成其职责
import json

# 装配 re 依赖，使 auth 使用标准接口完成其职责
import re

# 装配 secrets 依赖，使 auth 使用标准接口完成其职责
import secrets

# 装配 Any 依赖，使 auth 使用标准接口完成其职责
from typing import Any

# 装配 urlencode 依赖，使 auth 使用标准接口完成其职责
from urllib.parse import urlencode

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, Query, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import RedirectResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# Shared source/account cooldowns supplement the existing short IP and persisted account limits.
from app.core import auth_throttle

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.core.ip_utils，避免在本模块复制其规则
from app.core.ip_utils import get_client_ip

# Authentication diagnostics contain only internal identity and decision results.
from app.core.request_logging import bind_request, request_step

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import SSOConfig

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import read_configuration_secret

# 复用共享边界 app.domains.platform.api.two_factor，避免在本模块复制其规则
from app.domains.platform.api.two_factor import router as two_factor_router

# 匿名发现只消化明确缺少组件的拒绝，其他授权异常保持原始错误响应。
from app.domains.platform.licensing_crypto import LicensingError

# 复用共享边界 app.domains.platform.models.employee_oauth_identity，避免在本模块复制其规则
from app.domains.platform.models.employee_oauth_identity import EmployeeOAuthIdentity

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.schemas.auth，避免在本模块复制其规则
from app.domains.platform.schemas.auth import ChangePasswordRequest, LoginRequest, ResetLockRequest

# 复用共享边界 app.domains.platform.services.auth_service，避免在本模块复制其规则
from app.domains.platform.services.auth_service import AuthService

# SSO 发现与 OAuth 新流程核对组件权益；已发起的回调仍可完成。
from app.domains.platform.services.licensing_enforcement import require_components

# 复用共享边界 app.domains.platform.services.oauth2_client，避免在本模块复制其规则
from app.domains.platform.services.oauth2_client import (
    OAuth2Client,
    OAuth2Config,
    OAuth2Error,
    oauth_http_client,
)

# 复用共享边界 app.domains.platform.services.two_factor_service，避免在本模块复制其规则
from app.domains.platform.services.two_factor_service import login_challenge

# 复用共享边界 app.utils.jwt_utils，避免在本模块复制其规则
from app.utils.jwt_utils import verify_token

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis, rate_limit_check


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/auth", tags=["Local authentication"])
# 调用 include_router 完成当前阶段的外部交互或状态处理。
router.include_router(two_factor_router)


# 业务意图：按 SSO 配置构造 OAuth2 客户端。
async def _sso_client(db: AsyncSession, config: SSOConfig) -> OAuth2Client:
    """按 SSO 配置构造 OAuth2 客户端。

    若配置绑定了凭证库 ID，会从企业配置密文读取 client_secret。

    Args:
        db: 异步数据库会话。
        config: 已启用的 SSO 配置。

    Returns:
        可发起授权与换码的 OAuth2Client。
    """
    # 准备 client_secret，作为当前流程的中间状态或输出数据。
    client_secret = None
    # 根据 config.credential_id is not None 选择对应业务分支。
    if config.credential_id is not None:
        # 调用 read_configuration_secret 获取 client_secret，供后续业务分支继续处理。
        client_secret = await read_configuration_secret(
            db,
            enterprise_id=config.enterprise_id,
            credential_id=config.credential_id,
            domain="employee_sso",
            purpose="client_secret",
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return OAuth2Client(
        OAuth2Config(
            client_id=config.client_id,
            client_secret=client_secret,
            scopes=config.scopes,
            redirect_uri=config.redirect_uri,
            issuer_url=config.issuer_url,
            discovery_url=config.discovery_url,
            authorization_endpoint=config.authorization_endpoint,
            token_endpoint=config.token_endpoint,
            userinfo_endpoint=config.userinfo_endpoint,
            jwks_uri=config.jwks_uri,
            subject_claim=config.subject_claim,
            email_claim=config.email_claim,
        ),
        timeout_seconds=settings.SSO_OAUTH_HTTP_TIMEOUT_SECONDS,
    )


# 业务意图：列出已启用的员工 SSO 提供方。
@router.get("/sso/providers")
async def list_sso_providers(db: AsyncSession = Depends(get_db)) -> Any:
    """列出已启用的员工 SSO 提供方。

    业务用途：登录页展示可选 SSO 入口。
    鉴权方式：公开接口，无 JWT。
    所需权限：无；不进入 `function.*` 目录。
    本接口不写 AuditService 审计日志。

    Args:
        db: 异步数据库会话。

    Returns:
        提供方只含 id/code/name/provider_type；availability 区分缺组件和未配置。
        仅缺少组件返回 200 空列表；许可失效和检查故障保留错误状态。
    """
    # 发现不是登录操作：仅在许可证有效且缺少 SSO 时返回空入口，不掩盖失效或检查故障。
    try:
        # 等待 require_components 完成 list_sso_providers 此阶段的边界操作
        await require_components(db, ("integrations.sso",))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except LicensingError as exc:
        # 用 exc.status_code、exc.code 守住此处前置约束，不满足合法路径时立即拒绝继续
        if exc.status_code != 403 or exc.code != "LICENSE_COMPONENT_NOT_AUTHORIZED":
            # 终止 list_sso_providers 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 将 success、exc.code 交还调用方，作为 list_sso_providers 的处理结果
        return success(data={"providers": [], "availability": "not_authorized", "reason_code": exc.code})
    # 调用 all 获取 rows，供后续业务分支继续处理。
    rows = (
        (
            await db.execute(
                select(SSOConfig).where(SSOConfig.enabled.is_(True)).order_by(SSOConfig.priority.desc(), SSOConfig.id)
            )
        )
        .scalars()
        .all()
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(
        data={
            # 有授权但没有启用提供方与缺少组件使用不同状态，匿名响应不暴露部署信息。
            "availability": "available" if rows else "not_configured",
            "reason_code": None,
            "providers": [
                {"id": row.id, "code": row.code, "name": row.name, "provider_type": row.provider_type} for row in rows
            ],
        }
    )


# 业务意图：开始 SSO 登录并下发授权地址。
@router.get("/sso/{provider_id}/login/start")
async def start_sso_login(provider_id: int, db: AsyncSession = Depends(get_db)) -> Any:
    """开始 SSO 登录并下发授权地址。

    业务用途：生成 PKCE + state + nonce，把校验材料存入 Redis。
    鉴权方式：公开接口，无 JWT。
    所需权限：无。
    state 为 `token_urlsafe(32)`，Redis 键 `employee_sso_state:{state}`，TTL 600 秒，
    负载 provider_id、PKCE verifier 与 nonce。

    Args:
        provider_id: SSO 配置 ID。
        db: 异步数据库会话。

    Returns:
        含 authorization_url 的成功响应；Redis 不可用时 503。
    """
    # 开始 OAuth 流程前检查组件，避免未授权调用读取凭据或占用 Redis state。
    await require_components(db, ("integrations.sso",))
    # 调用 scalar 获取 config，供后续业务分支继续处理。
    config = await db.scalar(select(SSOConfig).where(SSOConfig.id == provider_id, SSOConfig.enabled.is_(True)))
    # 根据 config is None 选择对应业务分支。
    if config is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_PROVIDER_NOT_FOUND", 404)
    # 调用 get_redis 获取 redis，供后续业务分支继续处理。
    redis = await get_redis()
    # 根据 redis is None 选择对应业务分支。
    if redis is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_STATE_STORE_UNAVAILABLE", 503)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _sso_client 获取 client，供后续业务分支继续处理。
        client = await _sso_client(db, config)
        # 调用 create_pkce_pair 获取 (verifier, challenge)，供后续业务分支继续处理。
        verifier, challenge = client.create_pkce_pair()
        # state/nonce 足够长且不可预测，防 CSRF 与重放。
        state = secrets.token_urlsafe(32)
        # 调用 token_urlsafe 获取 nonce，供后续业务分支继续处理。
        nonce = secrets.token_urlsafe(32)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with oauth_http_client(client.timeout_seconds) as http:
            # 调用 resolve_metadata 获取 metadata，供后续业务分支继续处理。
            metadata = await client.resolve_metadata(http)
        # 使用 SET + EX 保留原有缓存/票据有效期。
        await redis.set(
            # 600 秒内必须回调；getdel 会一次性销毁 state。
            f"employee_sso_state:{state}",
            json.dumps(
                {
                    "provider_id": config.id,
                    "verifier": verifier,
                    "nonce": nonce,
                }
            ),
            ex=600,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return success(
            data={
                "authorization_url": client.authorization_url(
                    metadata,
                    state=state,
                    code_challenge=challenge,
                    nonce=nonce,
                )
            }
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OAuth2Error as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(exc.message_key, exc.status_code)


# 业务意图：处理 SSO 回调：校验 state、换码并签发登录 ticket。
@router.get("/sso/callback")
async def complete_sso_login(
    request: Request,
    code: str = Query(..., min_length=1, max_length=4096),
    state: str = Query(..., min_length=20, max_length=256),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """处理 SSO 回调：校验 state、换码并签发登录 ticket。

    业务用途：IdP 带 code/state 回跳后，完成身份绑定并跳回前端登录页。
    鉴权方式：公开回调，无 JWT。
    所需权限：无。
    state 校验：长度 20-256，`getdel employee_sso_state:{state}` 一次性消费，
    缺失/过期返回 `SSO_STATE_INVALID`。
    ticket 换发：写入 `employee_sso_ticket:{ticket}`，TTL 60 秒，绑定 user_id、认证版本、提供方和 2FA 策略。
    来源白名单检查通过后才创建 ticket；平台令牌在兑换时重新校验后签发。
    重定向：固定跳 `FRONTEND_URL/login?sso_ticket=`，不接受外部 redirect 参数。
    审计日志：本路由不写 AuditService。

    Args:
        request: HTTP 请求，用于检查回调来源 IP。
        code: IdP 授权码，长度 1-4096。
        state: 与起始登录一致的 CSRF/PKCE 状态。
        db: 异步数据库会话。

    Returns:
        303 重定向到前端登录页。
    """
    # 调用 get_redis 获取 redis，供后续业务分支继续处理。
    redis = await get_redis()
    # 根据 redis is None 选择对应业务分支。
    if redis is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_STATE_STORE_UNAVAILABLE", 503)
    # 一次性取出，防止授权码被重放。
    raw = await redis.getdel(f"employee_sso_state:{state}")
    # 根据 not raw 选择对应业务分支。
    if not raw:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_STATE_INVALID", 400)
    # 调用 loads 获取 state_data，供后续业务分支继续处理。
    state_data = json.loads(raw)
    # 调用 scalar 获取 config，供后续业务分支继续处理。
    config = await db.scalar(
        select(SSOConfig).where(
            SSOConfig.id == int(state_data["provider_id"]),
            SSOConfig.enabled.is_(True),
        )
    )
    # 根据 config is None 选择对应业务分支。
    if config is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_PROVIDER_NOT_FOUND", 404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _sso_client 获取 client，供后续业务分支继续处理。
        client = await _sso_client(db, config)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with oauth_http_client(client.timeout_seconds) as http:
            # 调用 resolve_metadata 获取 metadata，供后续业务分支继续处理。
            metadata = await client.resolve_metadata(http)
            # 调用 exchange_code 获取 tokens，供后续业务分支继续处理。
            tokens = await client.exchange_code(
                http,
                metadata,
                code=code,
                # 用起始登录时存下的 PKCE verifier 换 token。
                code_verifier=state_data["verifier"],
            )
            # 调用 identity_from_tokens 获取 identity，供后续业务分支继续处理。
            identity = await client.identity_from_tokens(
                http,
                metadata,
                tokens,
                nonce=state_data["nonce"],
            )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OAuth2Error as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(exc.message_key, exc.status_code)
    # 绑定查询、用户范围核验和写入处于同一事务，邮箱只能用于首次绑定普通员工。
    async with transactional_session(db):
        # 异步调用完成后保留 binding，供 complete_sso_login 后续步骤使用
        binding = await db.scalar(
            select(EmployeeOAuthIdentity)
            .where(
                EmployeeOAuthIdentity.sso_config_id == config.id,
                EmployeeOAuthIdentity.subject == identity.subject,
            )
            .with_for_update()
        )
        # 已绑定 subject 不得因用户删除而回退匹配另一个同邮箱账户。
        user = None
        # 依据 binding 区分处理路径，保证 complete_sso_login 只执行适用分支
        if binding is not None:
            # 异步调用完成后保留 user，供 complete_sso_login 后续步骤使用
            user = await db.scalar(
                select(User)
                .where(User.id == binding.user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        # 依据 identity.email、identity.claims.get 区分处理路径，保证 complete_sso_login 只执行适用分支
        elif (
            identity.email
            and identity.claims.get("email_verified") is True
            and identity.claims.get("email") == identity.email
        ):
            # 高权限或自定义权限账号必须显式绑定，不能通过邮箱所有权自动获得权限。
            user = await db.scalar(
                select(User)
                .where(
                    User.enterprise_id == config.enterprise_id,
                    User.email == identity.email,
                    User.role == "employee",
                    User.custom_role_id.is_(None),
                    User.deleted_at.is_(None),
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        # 无论通过哪条路径命中，都必须属于本 SSO 企业且仍处于可登录状态。
        if (
            user is None
            or not user.is_active
            or user.deleted_at is not None
            or user.enterprise_id != config.enterprise_id
        ):
            # 将 error 交还调用方，作为 complete_sso_login 的处理结果
            return error("SSO_IDENTITY_NOT_BOUND", 403)
        # 登录策略在锁定的用户快照上执行，避免停用或权限迁移竞态。
        access_error = await AuthService.get_login_access_error(db, user, get_client_ip(request))
        # 根据 access_error 识别可提前完成的路径，避免继续执行后续步骤
        if access_error:
            # 将 error、access_error 交还调用方，作为 complete_sso_login 的处理结果
            return error(access_error, 403)
        # 经 datetime.now(…).replace 取得 now，供 complete_sso_login 后续步骤使用
        now = datetime.now(UTC).replace(tzinfo=None)
        # subject 绑定完成后即为权威身份关联，后续登录不依赖邮箱是否变化。
        if binding is None:
            # 通过 db.add 维护 complete_sso_login 的阶段集合，使后续成员处理基于最新状态
            db.add(
                EmployeeOAuthIdentity(
                    user_id=user.id,
                    sso_config_id=config.id,
                    subject=identity.subject,
                    email=identity.email,
                    last_verified_at=now,
                )
            )
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 保存 binding.email 的阶段状态，供 complete_sso_login 后续判断与输出复用
            binding.email = identity.email
            # 保存 binding.last_verified_at 的阶段状态，供 complete_sso_login 后续判断与输出复用
            binding.last_verified_at = now
        # 提交前冻结票据身份，避免会话过期后同步访问 ORM 或并发改密后签发新版本票据。
        ticket_identity = {
            "user_id": user.id,
            "auth_version": user.auth_version or 0,
            # 策略取自可信服务端配置；浏览器不能通过兑换参数选择绕过 2FA。
            "provider_id": config.id,
            "require_two_factor": config.require_two_factor is not False,
        }
    # 调用 token_urlsafe 获取 ticket，供后续业务分支继续处理。
    ticket = secrets.token_urlsafe(32)
    # 使用 SET + EX 保留原有缓存/票据有效期。
    await redis.set(
        # ticket 只活 60 秒，前端必须立刻换会话。
        f"employee_sso_ticket:{ticket}",
        json.dumps(ticket_identity),
        ex=60,
    )
    # 调用 urlencode 获取 query，供后续业务分支继续处理。
    query = urlencode({"sso_ticket": ticket})
    # 重定向目标只取自 FRONTEND_URL，不接受回调参数里的任意 URL。
    return RedirectResponse(f"{settings.FRONTEND_URL.rstrip('/')}/login?{query}", status_code=303)


# 业务意图：用一次性 SSO ticket 换取登录令牌。
@router.post("/sso/session/{ticket}")
async def exchange_sso_ticket(ticket: str, request: Request, db: AsyncSession = Depends(get_db)) -> Any:
    """用一次性 SSO ticket 换取登录令牌。

    业务用途：前端拿回调里的 ticket，经当前用户状态和来源检查后签发 JWT。
    鉴权方式：公开接口，但 ticket 只能 `getdel` 一次。
    所需权限：无。
    审计日志：本路由不写 AuditService。

    Args:
        ticket: 回调签发的一次性票据。
        request: HTTP 请求，用于检查兑换来源 IP。
        db: 异步数据库会话，用于重新读取用户及规则、创建会话。

    Returns:
        按提供方策略返回 2FA 挑战或 token/refresh_token/user；失效票据返回 400。
    """
    # Ticket values stay out of logs; only the stage and subsequently verified identity are attached.
    bind_request(action="auth.sso_exchange", stage="ticket_validation")
    # 调用 get_redis 获取 redis，供后续业务分支继续处理。
    redis = await get_redis()
    # 根据 redis is None 选择对应业务分支。
    if redis is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_STATE_STORE_UNAVAILABLE", 503)
    # 调用 getdel 获取 raw，供后续业务分支继续处理。
    raw = await redis.getdel(f"employee_sso_ticket:{ticket}")
    # 根据 not raw 选择对应业务分支。
    if not raw:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_TICKET_INVALID", 400)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 loads 获取 ticket_data，供后续业务分支继续处理。
        ticket_data = json.loads(raw)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_TICKET_INVALID", 400)
    if not isinstance(ticket_data, dict):
        return error("SSO_TICKET_INVALID", 400)
    user_id = ticket_data.get("user_id")
    provider_id = ticket_data.get("provider_id")
    auth_version = ticket_data.get("auth_version")
    ticket_policy = ticket_data.get("require_two_factor")
    if (
        type(user_id) is not int
        or user_id <= 0
        or type(provider_id) is not int
        or provider_id <= 0
        or type(auth_version) is not int
        or auth_version < 0
        or type(ticket_policy) is not bool
    ):
        return error("SSO_TICKET_INVALID", 400)

    config = await db.scalar(
        select(SSOConfig)
        .where(SSOConfig.id == provider_id, SSOConfig.enabled.is_(True))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if config is None:
        return error("SSO_PROVIDER_NOT_FOUND", 404)
    # 调用 scalar 获取 user，供后续业务分支继续处理。
    user = await db.scalar(select(User).where(User.id == user_id, User.deleted_at.is_(None)).with_for_update())
    # 根据 user is None 选择对应业务分支。
    if user is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_IDENTITY_NOT_BOUND", 403)
    # The identity comes from the current database row, never directly from the one-time ticket.
    bind_request(user_id=user.id, enterprise_id=user.enterprise_id)
    if auth_version != (user.auth_version or 0):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("SSO_TICKET_INVALID", 400)
    # 调用 get_login_access_error 获取 access_error，供后续业务分支继续处理。
    access_error = await AuthService.get_login_access_error(db, user, get_client_ip(request))
    # 根据 access_error 选择对应业务分支。
    if access_error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(access_error, 403)
    if config.enterprise_id != user.enterprise_id:
        return error("SSO_PROVIDER_NOT_FOUND", 404)
    require_two_factor = ticket_policy or config.require_two_factor is not False
    # SSO 策略仅作用于本入口；密码登录仍对已绑定的 TOTP 无条件发出挑战。
    if require_two_factor and getattr(user, "totp_secret", None):
        # A successful ticket exchange can intentionally stop at the second-factor challenge.
        request_step("second_factor_policy", outcome="required", reason="second_factor_required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return success(data=login_challenge(user))
    # Distinguish an explicit provider policy from an account that has no second factor configured.
    request_step(
        "second_factor_policy",
        outcome="skipped",
        reason="provider_policy_disabled" if not require_two_factor else "second_factor_not_configured",
    )
    # 调用 create_login_session 获取 tokens，供后续业务分支继续处理。
    tokens = await AuthService.create_login_session(db, user)
    # 调用 bind_request 完成 exchange_sso_ticket 此阶段的边界操作
    bind_request(stage="session")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data={"token": tokens["token"], "refresh_token": tokens["refresh_token"], "user": user.to_dict()})


# 业务意图：本地账号密码登录。
@router.post("/login")
async def login(
    request: Request,
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """本地账号密码登录。

    业务用途：校验口令后签发 access/refresh token。
    鉴权方式：公开接口，按客户端 IP 限流。
    所需权限：无；不进入 `function.*` 目录。
    限流：`LOGIN_RATE_LIMIT_PER_MINUTE` 次 / 60 秒，配置默认 10 次。
    失败 5 次会锁 30 分钟；还会校验企业启用状态与 admin_login IP 白名单。
    审计日志：本路由不写 AuditService。

    Args:
        request: HTTP 请求，用于取客户端 IP。
        body: 用户名与密码。
        db: 异步数据库会话。

    Returns:
        成功时返回 token/refresh_token/user；失败 401/403/429。
    """
    # 调用 get_client_ip 获取 ip，供后续业务分支继续处理。
    ip = get_client_ip(request)
    # 调用 rate_limit_check 获取 allowed，供后续业务分支继续处理。
    allowed = await rate_limit_check(
        # 按 IP 而不是用户名限流，防止撒布式猜解密码。
        f"login_rate_limit:{ip or 'unknown'}",
        settings.LOGIN_RATE_LIMIT_PER_MINUTE,
        60,
    )
    # 根据 not allowed 选择对应业务分支。
    if not allowed:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("COMMON_RATE_LIMITED", 429)

    # 调用 strip 获取 username，供后续业务分支继续处理。
    bind_request(action="auth.login", stage="credentials")
    # 经 body.username.strip 取得 username，供 login 后续步骤使用
    username = body.username.strip()
    # 调用 strip 获取 password，供后续业务分支继续处理。
    password = body.password.strip()
    # 根据 not username or not password 选择对应业务分支。
    if not username or not password:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_CREDENTIALS_REQUIRED", 400)

    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = (
        await db.execute(
            select(User)
            .where(
                User.username == username,
                User.deleted_at.is_(None),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    # Resolve real accounts to a stable ID; unknown usernames still contribute to source-wide detection.
    principal = f"user:{user.id}" if user is not None else f"unknown:{username.casefold()}"
    # 异步调用完成后保留 cooldown，供 login 后续步骤使用
    cooldown = await auth_throttle.check_attempt(ip, principal)
    # 根据 cooldown 识别可提前完成的路径，避免继续执行后续步骤
    if cooldown:
        # 将 auth_throttle.cooldown_response、cooldown 交还调用方，作为 login 的处理结果
        return auth_throttle.cooldown_response(cooldown)
    # Unknown names consume the same source failure policy without revealing account existence.
    if user is None:
        # 异步调用完成后保留 cooldown，供 login 后续步骤使用
        cooldown = await auth_throttle.record_failure(ip, principal)
        # 根据 cooldown 识别可提前完成的路径，避免继续执行后续步骤
        if cooldown:
            # 将 auth_throttle.cooldown_response、cooldown 交还调用方，作为 login 的处理结果
            return auth_throttle.cooldown_response(cooldown)
        # 将 error 交还调用方，作为 login 的处理结果
        return error("AUTH_LOGIN_FAILED", 401)
    # 调用 get_login_access_error 获取 access_error，供后续业务分支继续处理。
    bind_request(user_id=user.id, enterprise_id=user.enterprise_id)
    # 异步调用完成后保留 access_error，供 login 后续步骤使用
    access_error = await AuthService.get_login_access_error(db, user, ip)
    # 根据 access_error 选择对应业务分支。
    if access_error:
        # 准备 status_code，作为当前流程的中间状态或输出数据。
        status_code = 403 if access_error == "AUTH_IP_RESTRICTED" else 401
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(access_error, status_code)

    # 根据 user.check_password(password) 选择对应业务分支。
    if user.check_password(password):
        # Password acceptance is one step; the final response distinguishes challenge issuance from login completion.
        request_step("password_verified")
        # 根据 getattr(user, 'totp_secret', None) 选择对应业务分支。
        if getattr(user, "totp_secret", None):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return success(data=login_challenge(user))
        # 调用 create_login_session 获取 tokens，供后续业务分支继续处理。
        tokens = await AuthService.create_login_session(db, user)
        # 调用 bind_request 完成 login 此阶段的边界操作
        bind_request(stage="session")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return success(
            data={
                "token": tokens["token"],
                "refresh_token": tokens["refresh_token"],
                "user": user.to_dict(),
            },
            message_key="COMMON_LOGIN_SUCCESS",
        )

    # 调用 record_login_failure 完成当前阶段的外部交互或状态处理。
    await AuthService.record_login_failure(db, user)
    # Persist the existing account failure before any optional Redis outage can reject the request.
    cooldown = await auth_throttle.record_failure(ip, principal)
    # 根据 cooldown 识别可提前完成的路径，避免继续执行后续步骤
    if cooldown:
        # 将 auth_throttle.cooldown_response、cooldown 交还调用方，作为 login 的处理结果
        return auth_throttle.cooldown_response(cooldown)
    # 将 error 交还调用方，作为 login 的处理结果
    return error("AUTH_LOGIN_FAILED", 401)


# 业务意图：登出并将令牌写入黑名单。
@router.post("/logout")
async def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Revoke the authenticated login. Untrusted body fields cannot select another session."""
    bind_request(action="auth.logout", stage="token_revocation")
    access = getattr(request.state, "verified_session", None)
    if not access or access.get("user_id") != current_user.id or not access.get("jti") or not access.get("exp"):
        return error("AUTH_TOKEN_INVALID", 401)
    await AuthService.revoke_session(db, user_id=current_user.id, access=access)
    request_step("access_revocation", outcome="committed")
    if access.get("family"):
        request_step("refresh_revocation", outcome="committed")
    return success(message_key="AUTH_LOGOUT_SUCCESS")


# 业务意图：获取当前登录用户资料。
@router.get("/profile")
async def profile(current_user: User = Depends(get_current_user)) -> Any:
    """获取当前登录用户资料。

    业务用途：前端刷新会话用户信息。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.profile`。
    本接口不写 AuditService 审计日志。

    Args:
        current_user: 当前登录用户。

    Returns:
        用户字典。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=current_user.to_dict())


# 业务意图：校验新密码强度并返回错误码。
def _password_error(password: str) -> str | None:
    """校验新密码强度并返回错误码。

    规则：至少 8 位，且同时包含大写、小写和数字。

    Args:
        password: 待校验密码。

    Returns:
        错误码；通过时返回 None。
    """
    # 根据 len(password) < 8 选择对应业务分支。
    if len(password) < 8:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "USER_PASSWORD_TOO_SHORT"
    # 根据 not re.search('[A-Z]', password) 选择对应业务分支。
    if not re.search(r"[A-Z]", password):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "USER_PASSWORD_NO_UPPER"
    # 根据 not re.search('[a-z]', password) 选择对应业务分支。
    if not re.search(r"[a-z]", password):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "USER_PASSWORD_NO_LOWER"
    # 根据 not re.search('\\d', password) 选择对应业务分支。
    if not re.search(r"\d", password):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "USER_PASSWORD_NO_DIGIT"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：修改当前用户密码并撤销旧令牌。
@router.put("/change-password")
async def change_password(
    request: Request,
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """修改当前用户密码并撤销旧令牌。

    业务用途：校验旧密码后设新密码，并使已签发 token 失效。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.change_password`。
    审计日志：本路由不写 AuditService。

    Args:
        request: HTTP 请求，用于解析当前 access token。
        body: 旧密码与新密码。
        current_user: 当前登录用户。
        db: 异步数据库会话。

    Returns:
        修改成功响应；旧密码错误或强度不足返回 400。
    """
    # An authenticated session must not become a separate oracle for unlimited old-password guesses.
    ip, principal = get_client_ip(request), f"user:{current_user.id}"
    # 异步调用完成后保留 cooldown，供 change_password 后续步骤使用
    cooldown = await auth_throttle.check_attempt(ip, principal)
    # 根据 cooldown 识别可提前完成的路径，避免继续执行后续步骤
    if cooldown:
        # 将 auth_throttle.cooldown_response、cooldown 交还调用方，作为 change_password 的处理结果
        return auth_throttle.cooldown_response(cooldown)
    # Old-password failures share the daily account and source history used by login and OTP verification.
    if not current_user.check_password(body.old_password):
        # 异步调用完成后保留 cooldown，供 change_password 后续步骤使用
        cooldown = await auth_throttle.record_failure(ip, principal)
        # 根据 cooldown 识别可提前完成的路径，避免继续执行后续步骤
        if cooldown:
            # 将 auth_throttle.cooldown_response、cooldown 交还调用方，作为 change_password 的处理结果
            return auth_throttle.cooldown_response(cooldown)
        # 将 error 交还调用方，作为 change_password 的处理结果
        return error("AUTH_OLD_PASSWORD_WRONG", 400)
    # 调用 _password_error 获取 strength_error，供后续业务分支继续处理。
    strength_error = _password_error(body.new_password)
    # 根据 strength_error 选择对应业务分支。
    if strength_error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(strength_error, 400)
    # 根据 body.old_password == body.new_password 选择对应业务分支。
    if body.old_password == body.new_password:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_PASSWORD_SAME", 400)

    # 准备 access_payload，作为当前流程的中间状态或输出数据。
    access_payload = None
    # 调用 get 获取 authorization，供后续业务分支继续处理。
    authorization = request.headers.get("authorization", "")
    # 根据 authorization.startswith('Bearer ') 选择对应业务分支。
    if authorization.startswith("Bearer "):
        # 调用 verify_token 获取 access_payload，供后续业务分支继续处理。
        access_payload = verify_token(
            authorization.removeprefix("Bearer "),
            expected_type="access",
        )
    # 调用 change_password_and_revoke_tokens 完成当前阶段的外部交互或状态处理。
    await AuthService.change_password_and_revoke_tokens(
        db,
        current_user,
        body.new_password,
        access_payload,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(message_key="AUTH_PASSWORD_CHANGED")


# 业务意图：管理员解除用户登录锁定。
@router.post("/reset-lock")
async def reset_lock(
    body: ResetLockRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """管理员解除用户登录锁定。

    业务用途：清空失败次数与锁定截止时间。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.reset_lock`，且角色必须是 admin。
    审计日志：本路由不写 AuditService。

    Args:
        body: 目标用户 ID。
        current_user: 当前管理员。
        db: 异步数据库会话。

    Returns:
        解锁后的用户字典；非管理员 403。
    """
    # 解锁是高风险操作，仅平台管理员可做。
    if not current_user.is_admin():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_PERMISSION_DENIED", 403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 reset_lock 完成当前阶段的外部交互或状态处理。
        await AuthService.reset_lock(db, body.user_id)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("COMMON_PARAM_ERROR", 400)
    # 调用 scalar_one_or_none 获取 user，供后续业务分支继续处理。
    user = (
        await db.execute(
            select(User).where(
                User.id == body.user_id,
                User.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    # 根据 user is None 选择对应业务分支。
    if user is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("USER_NOT_FOUND", 404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=user.to_dict(), message_key="AUTH_LOCK_RESET")


# 业务意图：用 refresh token 轮换新的令牌对。
@router.post("/refresh")
async def refresh_token(
    request: Request,
    body: dict[str, Any] = Body(...),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """用 refresh token 轮换新的令牌对。

    业务用途：按当前后台来源规则延长会话，并检查企业是否仍启用。
    鉴权方式：无 access token，凭 body 中的 refresh_token。
    所需权限：无；不进入 `function.*` 目录。
    审计日志：本路由不写 AuditService。

    Args:
        request: HTTP 请求，用于检查刷新来源 IP。
        body: 必须含 `refresh_token`。
        db: 异步数据库会话。

    Returns:
        新的 token 对；企业停用或令牌无效时 401，来源受限时 403 且不消耗旧令牌。
    """
    # 调用 get 获取 token，供后续业务分支继续处理。
    # Direct refresh rejections share one operation and retain their specific error codes.
    bind_request(action="auth.refresh", stage="refresh_validation")
    # 经 body.get 取得 token，供 refresh_token 后续步骤使用
    token = body.get("refresh_token")
    # 根据 not isinstance(token, str) or not token 选择对应业务分支。
    if not isinstance(token, str) or not token:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_REFRESH_TOKEN_REQUIRED", 400)
    # 调用 verify_token 获取 payload，供后续业务分支继续处理。
    payload = verify_token(token, expected_type="refresh")
    # 根据 not payload or not payload.get('user_id') 选择对应业务分支。
    if not payload or not payload.get("user_id"):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_TOKEN_INVALID", 401)
    # 调用 get 获取 user，供后续业务分支继续处理。
    user = await db.get(User, int(payload["user_id"]))
    # 根据 user is None 选择对应业务分支。
    if user is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_TOKEN_INVALID", 401)
    # 根据 user.enterprise_id is not None 选择对应业务分支。
    if user.enterprise_id is not None:
        # 调用 get 获取 enterprise，供后续业务分支继续处理。
        enterprise = await db.get(Enterprise, user.enterprise_id)
        # refresh 也要拦企业停用，避免禁用企业用旧令牌续期。
        if enterprise is None or not enterprise.is_active:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return error("ENTERPRISE_DISABLED", 401)
    # 调用 get_management_ip_access_error 获取 access_error，供后续业务分支继续处理。
    access_error = await AuthService.get_management_ip_access_error(db, user, get_client_ip(request))
    # 根据 access_error 选择对应业务分支。
    if access_error:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error(access_error, 403)
    # 调用 rotate_refresh_token 获取 new_tokens，供后续业务分支继续处理。
    bind_request(user_id=user.id, enterprise_id=user.enterprise_id, stage="refresh_rotation")
    # 异步调用完成后保留 new_tokens，供 refresh_token 后续步骤使用
    new_tokens = await AuthService.rotate_refresh_token(db, token)
    # 根据 not new_tokens 选择对应业务分支。
    if not new_tokens:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return error("AUTH_TOKEN_INVALID", 401)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return success(data=new_tokens, message_key="AUTH_TOKEN_REFRESHED")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
