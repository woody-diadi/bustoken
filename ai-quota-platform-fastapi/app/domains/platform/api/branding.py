"""Public and authenticated enterprise-branding API.

企业品牌的公开读取与登录态管理 API。

公开接口无 JWT，不进入 `function.*` 目录；管理接口走 Bearer JWT。
写入：admin 或本企业 enterprise_owner；读取还允许本企业 operations_admin。
平台品牌写入仅 admin，读取允许 admin 与 operations_admin。
写操作通过 `_audit` 记录 `brand.*` 动作码，且 `is_privileged=True`。
"""

# 模块说明：实现 branding 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 hashlib 依赖，使 branding 使用标准接口完成其职责
import hashlib

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Header,
    Query,
    Request,
    UploadFile,
)

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse, Response

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import commit, response

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import SSOConfig

# 复用共享边界 app.domains.platform.models.branding，避免在本模块复制其规则
from app.domains.platform.models.branding import (
    BrandAsset,
    BrandProfile,
    BrandProfileVersion,
    EnterpriseBrandDomain,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.platform.services.branding，避免在本模块复制其规则
from app.domains.platform.services.branding import (
    ASSET_LIMITS,
    OBJECT_STORE,
    BrandChange,
    BrandingError,
    affected_hosts,
    create_domain,
    enterprise_profile,
    invalidate_brand_cache,
    list_versions,
    management_snapshot,
    platform_profile,
    publish_draft,
    resolve_public_brand,
    restore_default,
    retire_asset,
    rollback_brand,
    save_draft,
    upload_asset,
    verify_domain,
)

# 新品牌定制写入与页面动作共享签名权益准入。
from app.domains.platform.services.licensing_enforcement import require_components

# 所有品牌上传复用有界文件读取与 multipart 清理。
from app.utils.uploads import BoundedUploadRoute, read_upload_bytes


# 调用 APIRouter 获取 router，供后续业务分支继续处理。
router = APIRouter(prefix="/api/v1", tags=["Enterprise Branding"], route_class=BoundedUploadRoute)


# 业务意图：把 BrandingError 翻译成统一 JSON 错误响应。
def _error(exc: BrandingError) -> JSONResponse:
    """把 BrandingError 翻译成统一 JSON 错误响应。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": exc.code, "data": {"error_code": exc.code}},
    )


# 业务意图：判断是否可以改某企业品牌。
def _can_manage(user: User, enterprise_id: int | None) -> bool:
    """判断是否可以改某企业品牌。

    管理员或该企业的 enterprise_owner 才能写入。
    """
    # 企业主只能改自家品牌，防止跨租户写入。
    return user.role == "admin" or (user.role == "enterprise_owner" and user.enterprise_id == enterprise_id)


# 业务意图：判断是否可以读某企业品牌管理视图。
def _can_read(user: User, enterprise_id: int | None) -> bool:
    """判断是否可以读某企业品牌管理视图。

    在写入角色之外，本企业 operations_admin 也可读。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return _can_manage(user, enterprise_id) or (user.role == "operations_admin" and user.enterprise_id == enterprise_id)


# 业务意图：解析并校验企业品牌档案。
async def _enterprise_scope(
    db: AsyncSession,
    user: User,
    enterprise_id: int | None = None,
    *,
    create: bool = False,
    write: bool = True,
):
    """解析并校验企业品牌档案。

    未传 enterprise_id 时落在当前用户企业；无权限或企业不存在时抛 BrandingError。

    Args:
        db: 异步数据库会话。
        user: 当前登录用户。
        enterprise_id: 目标企业，默认取当前用户企业。
        create: 档案不存在时是否创建。
        write: True 走写入角色，False 走读取角色。

    Returns:
        企业品牌档案。
    """
    # 准备 target，作为当前流程的中间状态或输出数据。
    target = user.enterprise_id if enterprise_id is None else enterprise_id
    # 准备 allowed，作为当前流程的中间状态或输出数据。
    allowed = _can_manage(user, target) if write else _can_read(user, target)
    # 根据 target is None or not allowed 选择对应业务分支。
    if target is None or not allowed:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_PERMISSION_DENIED", 403)
    # 根据 await db.get(Enterprise, target) is None 选择对应业务分支。
    if await db.get(Enterprise, target) is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("enterprise_not_found", 404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await enterprise_profile(db, target, create=create)


# 业务意图：校验平台级品牌档案权限。
async def _platform_scope(db: AsyncSession, user: User, *, create: bool = False, write: bool = True):
    """校验平台级品牌档案权限。

    写入仅 admin；读取还允许 operations_admin。
    """
    # 平台品牌写入锁死 admin；operations_admin 只能看。
    if user.role != "admin" and (write or user.role != "operations_admin"):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise BrandingError("BRAND_PERMISSION_DENIED", 403)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await platform_profile(db, create=create)


# 业务意图：记录品牌写操作的特权审计日志。
async def _audit(db: AsyncSession, user: User, action: str, profile, detail: dict | None = None) -> None:
    """记录品牌写操作的特权审计日志。

    目标类型固定为 `brand_profile`，`is_privileged=True`。
    """
    # 调用 log 完成当前阶段的外部交互或状态处理。
    await AuditService.log(
        db,
        user_id=user.id,
        enterprise_id=profile.enterprise_id,
        action=action,
        target_type="brand_profile",
        target_id=profile.id,
        detail=detail,
        # 品牌变更会影响登录页公开形象，统一按特权操作入审计。
        is_privileged=True,
    )


# 业务意图：保存草稿并记录 `brand.draft.update`。
def _revision(body: dict, key: str = "expected_profile_version") -> int:
    value = body.get(key)
    if type(value) is not int or value < (0 if key == "expected_profile_version" else 1):
        raise BrandingError("BRAND_VERSION_CONFLICT", 409)
    return value


async def _finish_change(request, db, user, profile, change: BrandChange, action, details=None):
    changed = profile.revision != change.revision
    public_change = changed and action != "brand.draft.update"
    hosts = await affected_hosts(db, profile) if public_change else ()
    if changed:
        await _audit(db, user, action, profile, details)
    await commit(db)
    if public_change:
        await invalidate_brand_cache(profile, old_slug=change.old_slug, hosts=hosts)
    return response(request, await management_snapshot(db, profile))


async def _restore(request, body, db, user, profile):
    change = BrandChange()
    await restore_default(db, profile, expected_revision=_revision(body), change=change)
    return await _finish_change(request, db, user, profile, change, "brand.restore_default")


async def _save(request, body, idempotency_key, db, user, profile):
    """保存草稿并记录 `brand.draft.update`。

    依赖 `Idempotency-Key` 避免重复提交。
    """
    # 草稿变更会影响后续品牌发布，因此在写入前核对组件权益。
    await require_components(db, ("branding.customization",))
    # 调用 save_draft 完成当前阶段的外部交互或状态处理。
    change = BrandChange()
    await save_draft(db, profile, body=body, user_id=user.id, idempotency_key=idempotency_key, change=change)
    return await _finish_change(request, db, user, profile, change, "brand.draft.update")


async def _upload(
    request: Request, asset_type: str, file: UploadFile, db: AsyncSession, user: User, profile: BrandProfile
) -> JSONResponse:
    """上传品牌素材并记录 `brand.asset.upload`。

    返回 201，URL 中带 sha256 前 16 位作为 digest。
    """
    # 授权检查先于文件读取，避免未授权上传占用临时存储和图像解码资源。
    await require_components(db, ("branding.customization",))
    # 素材类型在读取前校验；服务层仍保留格式、像素和二次大小验证。
    if asset_type not in ASSET_LIMITS:
        # 完成 file.close 的资源收尾，避免 _upload 结束后继续占用该资源
        await file.close()
        # 终止 _upload 此条失败路径，将异常交给调用方决定后续处理
        raise BrandingError("BRAND_ASSET_INVALID")
    # 异步调用完成后保留 content，供 _upload 后续步骤使用
    content = await read_upload_bytes(file, ASSET_LIMITS[asset_type]["bytes"])
    # 异步调用完成后保留 asset，供 _upload 后续步骤使用
    asset = await upload_asset(
        db,
        profile,
        asset_type=asset_type,
        content=content,
        claimed_mime=file.content_type,
        user_id=user.id,
    )
    # 调用 _audit 完成当前阶段的外部交互或状态处理。
    await _audit(db, user, "brand.asset.upload", profile, {"asset_id": asset.id, "asset_type": asset.asset_type})
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await commit(db)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(
        request,
        {
            "id": asset.id,
            "asset_type": asset.asset_type,
            "url": f"/api/v1/branding/assets/{asset.id}/{asset.sha256[:16]}",
            "mime_type": asset.mime_type,
            "byte_size": asset.byte_size,
            "width": asset.width,
            "height": asset.height,
            "sha256": asset.sha256,
        },
        status_code=201,
    )


# 业务意图：发布草稿并记录 `brand.publish`。
async def _publish(request, body, idempotency_key, db, user, profile):
    """发布草稿并记录 `brand.publish`。

    依赖 `expected_profile_version` 做乐观锁定，防并发覆盖。
    """
    # 发布会改变公开品牌状态，恢复默认入口仍单独保持可用。
    await require_components(db, ("branding.customization",))
    # 调用 publish_draft 获取 version，供后续业务分支继续处理。
    change = BrandChange()
    version = await publish_draft(
        db,
        profile,
        draft_version_id=_revision(body, "draft_version_id"),
        expected_revision=_revision(body),
        idempotency_key=idempotency_key,
        publish_note=body.get("publish_note"),
        user_id=user.id,
        change=change,
    )
    return await _finish_change(request, db, user, profile, change, "brand.publish", {"version_id": version.id})


async def _rollback(request, body, db, user, profile):
    """回滚到历史版本并记录 `brand.rollback`。"""
    # 历史版本回滚仍会恢复自定义品牌，只有恢复默认的安全入口免于此门禁。
    await require_components(db, ("branding.customization",))
    # 调用 rollback_brand 获取 version，供后续业务分支继续处理。
    change = BrandChange()
    version = await rollback_brand(
        db,
        profile,
        version_id=_revision(body, "version_id"),
        expected_revision=_revision(body),
        change=change,
    )
    return await _finish_change(request, db, user, profile, change, "brand.rollback", {"version_id": version.id})


@router.get("/public/branding")
async def public_branding(request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """按访问 Host 解析公开品牌。

    业务用途：登录页按域名展示企业 LOGO/主题。
    鉴权方式：公开接口，无 JWT。
    所需权限：无。
    缓存：`public, max-age=60, stale-if-error=300`，带 ETag。
    本接口不写 AuditService 审计日志。
    """
    # 调用 resolve_public_brand 获取 data，供后续业务分支继续处理。
    data = await resolve_public_brand(db, host=request.url.hostname or request.headers.get("host"))
    # 调用 hexdigest 获取 etag，供后续业务分支继续处理。
    etag = hashlib.sha256(str(sorted(data.items())).encode()).hexdigest()
    # 调用 response 获取 result，供后续业务分支继续处理。
    result = response(request, data)
    # 公开品牌允许短缓存，避免登录页每次打库。
    result.headers.update({"ETag": f'"{etag}"', "Cache-Control": "public, max-age=60, stale-if-error=300"})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：按品牌 slug 解析公开品牌。
@router.get("/public/branding/{brand_slug}")
async def public_branding_slug(brand_slug: str, request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """按品牌 slug 解析公开品牌。

    业务用途：前端已知 slug 时直接取品牌。
    鉴权方式：公开接口，无 JWT。
    所需权限：无。
    缓存策略与 Host 接口相同。
    """
    # 调用 resolve_public_brand 获取 data，供后续业务分支继续处理。
    data = await resolve_public_brand(db, slug=brand_slug)
    # 调用 hexdigest 获取 etag，供后续业务分支继续处理。
    etag = hashlib.sha256(str(sorted(data.items())).encode()).hexdigest()
    # 调用 response 获取 result，供后续业务分支继续处理。
    result = response(request, data)
    # 调用 update 完成当前阶段的外部交互或状态处理。
    result.headers.update({"ETag": f'"{etag}"', "Cache-Control": "public, max-age=60, stale-if-error=300"})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：按 SSO 提供方编码解析公开品牌。
@router.get("/public/branding/sso-provider/{provider_code}")
async def public_branding_sso_provider(
    provider_code: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    """按 SSO 提供方编码解析公开品牌。

    业务用途：SSO 登录页按提供方展示对应企业品牌。
    鉴权方式：公开接口，无 JWT。
    所需权限：无。
    提供方不存在或未启用时仍返回平台默认品牌。
    """
    # 调用 scalar 获取 config，供后续业务分支继续处理。
    config = await db.scalar(
        select(SSOConfig).where(
            SSOConfig.code == provider_code,
            SSOConfig.enabled.is_(True),
        )
    )
    # 调用 resolve_public_brand 获取 data，供后续业务分支继续处理。
    data = await resolve_public_brand(
        db,
        enterprise_id=config.enterprise_id if config else None,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(request, data)


# 业务意图：输出已发布品牌素材。
@router.get("/public/brand-assets/{asset_id}/{digest}")
async def public_brand_asset(asset_id: int, digest: str, db: AsyncSession = Depends(get_db)) -> Response:
    """输出已发布品牌素材。

    业务用途：登录页加载 LOGO/背景/图标。
    鉴权方式：公开接口，无 JWT。
    所需权限：无。
    只有 active 且被当前发布版本引用的素材可访问；digest 必须是 sha256 前缀。
    缓存：`public, max-age=31536000, immutable`。
    """
    # 调用 get 获取 asset，供后续业务分支继续处理。
    asset = await db.get(BrandAsset, asset_id)
    # digest 只校前缀，且未发布/已下线素材不能被猜中。
    if asset is None or asset.status != "active" or not asset.sha256.startswith(digest):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Response(status_code=404)
    # 调用 scalar 获取 active_reference，供后续业务分支继续处理。
    active_reference = await db.scalar(
        select(BrandProfile.id)
        .join(BrandProfileVersion, BrandProfile.active_version_id == BrandProfileVersion.id)
        .where(
            or_(
                BrandProfileVersion.logo_asset_id == asset.id,
                BrandProfileVersion.login_background_asset_id == asset.id,
                BrandProfileVersion.favicon_asset_id == asset.id,
            )
        )
    )
    # 只有被当前发布版本引用的素材才对外可见。
    if active_reference is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Response(status_code=404)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get 获取 content，供后续业务分支继续处理。
        content = await OBJECT_STORE.get(asset.storage_key)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Response(status_code=404)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Response(
        content=content,
        media_type=asset.mime_type,
        # 内容按哈希地址化，可长期不变缓存。
        headers={"Cache-Control": "public, max-age=31536000, immutable", "ETag": f'"{asset.sha256}"'},
    )


# 业务意图：下载管理端品牌素材，含未发布草稿。
@router.get("/branding/assets/{asset_id}/{digest}")
async def managed_brand_asset(
    asset_id: int,
    digest: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """下载管理端品牌素材，含未发布草稿。

    业务用途：品牌编辑页预览素材。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.managed_brand_asset`，且须能 `_can_manage` 该素材所属企业。
    缓存：`private, no-store`，避免草稿素材被公共缓存。
    本接口不写 AuditService 审计日志。
    """
    # 调用 get 获取 asset，供后续业务分支继续处理。
    asset = await db.get(BrandAsset, asset_id)
    # 根据 asset is None or not asset.sha256.startswith(digest) 选择对应业务分支。
    if asset is None or not asset.sha256.startswith(digest):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Response(status_code=404)
    # 根据 not _can_manage(current_user, asset.enterprise_id) 选择对应业务分支。
    if not _can_manage(current_user, asset.enterprise_id):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Response(status_code=403)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 get 获取 content，供后续业务分支继续处理。
        content = await OBJECT_STORE.get(asset.storage_key)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except OSError:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Response(status_code=404)
    # 管理端素材可能是未发布草稿，禁止共享缓存。
    return Response(content=content, media_type=asset.mime_type, headers={"Cache-Control": "private, no-store"})


# 业务意图：读取当前企业的品牌管理快照。
@router.get("/enterprise/branding")
async def get_enterprise_branding(
    request: Request, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """读取当前企业的品牌管理快照。

    业务用途：企业品牌配置页加载草稿与当前发布版。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_enterprise_branding` + `_can_read`。
    本接口不写 AuditService 审计日志。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, await management_snapshot(db, await _enterprise_scope(db, current_user, write=False)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：读取当前登录用户企业的已发布品牌。
@router.get("/branding/current")
async def current_authenticated_branding(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """读取当前登录用户企业的已发布品牌。

    业务用途：登录后控制台应用企业主题。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.current_authenticated_branding`；不再要求品牌管理角色。
    本接口不写 AuditService 审计日志。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return response(
        request,
        await resolve_public_brand(db, enterprise_id=current_user.enterprise_id),
    )


# 业务意图：保存当前企业品牌草稿。
@router.put("/enterprise/branding/draft")
async def put_enterprise_draft(
    request: Request,
    body: dict = Body(...),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """保存当前企业品牌草稿。

    业务用途：更新未发布的品牌配置。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.put_enterprise_draft` + `_can_manage`。
    审计日志：`brand.draft.update`。
    必须携带 `Idempotency-Key`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _save(
            request, body, idempotency_key, db, current_user, await _enterprise_scope(db, current_user, create=True)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：上传当前企业品牌素材。
@router.post(
    "/enterprise/branding/assets", responses={413: {"description": "Upload body or asset exceeds its byte limit."}}
)
async def post_enterprise_asset(
    request: Request,
    asset_type: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """上传当前企业品牌素材。

    业务用途：上传 LOGO/背景/图标等资产。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.post_enterprise_asset` + `_can_manage`。
    审计日志：`brand.asset.upload`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _upload(
            request, asset_type, file, db, current_user, await _enterprise_scope(db, current_user, create=True)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：下线当前企业的品牌素材。
@router.delete("/enterprise/branding/assets/{asset_id}")
async def delete_enterprise_asset(
    asset_id: int, request: Request, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """下线当前企业的品牌素材。

    业务用途：将素材标为 retire，不再可公开访问。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.delete_enterprise_asset` + `_can_manage`。
    审计日志：`brand.asset.retire`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_scope 获取 profile，供后续业务分支继续处理。
        profile = await _enterprise_scope(db, current_user)
        # 调用 retire_asset 完成当前阶段的外部交互或状态处理。
        await retire_asset(db, profile, asset_id)
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(db, current_user, "brand.asset.retire", profile, {"asset_id": asset_id})
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, {"retired": True})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：发布当前企业品牌草稿。
@router.post("/enterprise/branding/publish")
async def publish_enterprise_branding(
    request: Request,
    body: dict = Body(...),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """发布当前企业品牌草稿。

    业务用途：把草稿变成登录页可见的正式版本。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.publish_enterprise_branding` + `_can_manage`。
    审计日志：`brand.publish`。
    body 需含 draft_version_id 与 expected_profile_version。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _publish(
            request, body, idempotency_key, db, current_user, await _enterprise_scope(db, current_user)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_PUBLISH_INCOMPLETE"))


# 业务意图：回滚当前企业品牌到历史版本。
@router.post("/enterprise/branding/rollback")
async def rollback_enterprise_branding(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """回滚当前企业品牌到历史版本。

    业务用途：发布出现问题时恢复旧版本。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.rollback_enterprise_branding` + `_can_manage`。
    审计日志：`brand.rollback`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _rollback(request, body, db, current_user, await _enterprise_scope(db, current_user))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_VERSION_NOT_FOUND", 404))


# 业务意图：将当前企业品牌恢复为平台默认。
@router.post("/enterprise/branding/restore-default")
async def restore_enterprise_branding(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """将当前企业品牌恢复为平台默认。

    业务用途：清掉定制品牌，回到系统默认样式。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.restore_enterprise_branding` + `_can_manage`。
    审计日志：`brand.restore_default`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_scope 获取 profile，供后续业务分支继续处理。
        profile = await _enterprise_scope(db, current_user)
        # 调用 restore_default 完成当前阶段的外部交互或状态处理。
        # 缺失版本沿用现有冲突响应，不能把空值转换为整数。
        return await _restore(request, body, db, current_user, profile)
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_VERSION_CONFLICT", 409))


# 业务意图：分页查询当前企业品牌版本。
@router.get("/enterprise/branding/versions")
async def enterprise_brand_versions(
    request: Request,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """分页查询当前企业品牌版本。

    业务用途：版本历史与回滚选择。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.enterprise_brand_versions` + `_can_read`。
    Args:
        page: 页码，默认 1。
        per_page: 每页条数，默认 20，上限 100。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request, await list_versions(db, await _enterprise_scope(db, current_user, write=False), page, per_page)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：读取平台级品牌管理快照。
@router.get("/platform/branding")
async def get_platform_branding(
    request: Request, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """读取平台级品牌管理快照。

    业务用途：系统默认品牌配置页。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_platform_branding`；admin 可读写，operations_admin 可读。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(request, await management_snapshot(db, await _platform_scope(db, current_user, write=False)))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：保存平台级品牌草稿。
@router.put("/platform/branding/draft")
async def put_platform_draft(
    request: Request,
    body: dict = Body(...),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """保存平台级品牌草稿。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.put_platform_draft`，仅 admin。
    审计日志：`brand.draft.update`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _save(
            request, body, idempotency_key, db, current_user, await _platform_scope(db, current_user, create=True)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：上传平台级品牌素材。
@router.post(
    "/platform/branding/assets", responses={413: {"description": "Upload body or asset exceeds its byte limit."}}
)
async def post_platform_asset(
    request: Request,
    asset_type: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """上传平台级品牌素材。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.post_platform_asset`，仅 admin。
    审计日志：`brand.asset.upload`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _upload(
            request, asset_type, file, db, current_user, await _platform_scope(db, current_user, create=True)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：发布平台级品牌草稿。
@router.post("/platform/branding/publish")
async def publish_platform_branding(
    request: Request,
    body: dict = Body(...),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """发布平台级品牌草稿。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.publish_platform_branding`，仅 admin。
    审计日志：`brand.publish`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _publish(request, body, idempotency_key, db, current_user, await _platform_scope(db, current_user))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_PUBLISH_INCOMPLETE"))


# 业务意图：回滚平台级品牌。
@router.post("/platform/branding/rollback")
async def rollback_platform_branding(
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """回滚平台级品牌。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.rollback_platform_branding`，仅 admin。
    审计日志：`brand.rollback`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _rollback(request, body, db, current_user, await _platform_scope(db, current_user))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_VERSION_NOT_FOUND", 404))


# 业务意图：分页查询平台级品牌版本。
@router.get("/platform/branding/versions")
async def platform_brand_versions(
    request: Request,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """分页查询平台级品牌版本。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.platform_brand_versions`；admin 或 operations_admin。
    Args:
        page: 页码，默认 1。
        per_page: 每页条数，默认 20，上限 100。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request, await list_versions(db, await _platform_scope(db, current_user, write=False), page, per_page)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：管理员按企业 ID 读取品牌快照。
@router.get("/enterprises/{enterprise_id}/branding")
async def get_admin_enterprise_branding(
    enterprise_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """管理员按企业 ID 读取品牌快照。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.get_admin_enterprise_branding` + `_can_read`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            await management_snapshot(db, await _enterprise_scope(db, current_user, enterprise_id, write=False)),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：管理员代某企业保存品牌草稿。
@router.put("/enterprises/{enterprise_id}/branding/draft")
async def put_admin_enterprise_draft(
    enterprise_id: int,
    request: Request,
    body: dict = Body(...),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """管理员代某企业保存品牌草稿。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.put_admin_enterprise_draft` + `_can_manage`。
    审计日志：`brand.draft.update`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _save(
            request,
            body,
            idempotency_key,
            db,
            current_user,
            await _enterprise_scope(db, current_user, enterprise_id, create=True),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：管理员代某企业上传品牌素材。
@router.post(
    "/enterprises/{enterprise_id}/branding/assets",
    responses={413: {"description": "Upload body or asset exceeds its byte limit."}},
)
async def post_admin_enterprise_asset(
    enterprise_id: int,
    request: Request,
    asset_type: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """管理员代某企业上传品牌素材。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.post_admin_enterprise_asset` + `_can_manage`。
    审计日志：`brand.asset.upload`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _upload(
            request,
            asset_type,
            file,
            db,
            current_user,
            await _enterprise_scope(db, current_user, enterprise_id, create=True),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：管理员代某企业发布品牌。
@router.post("/enterprises/{enterprise_id}/branding/publish")
async def publish_admin_enterprise_branding(
    enterprise_id: int,
    request: Request,
    body: dict = Body(...),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """管理员代某企业发布品牌。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.publish_admin_enterprise_branding` + `_can_manage`。
    审计日志：`brand.publish`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _publish(
            request, body, idempotency_key, db, current_user, await _enterprise_scope(db, current_user, enterprise_id)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_PUBLISH_INCOMPLETE"))


# 业务意图：管理员代某企业回滚品牌。
@router.post("/enterprises/{enterprise_id}/branding/rollback")
async def rollback_admin_enterprise_branding(
    enterprise_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """管理员代某企业回滚品牌。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.rollback_admin_enterprise_branding` + `_can_manage`。
    审计日志：`brand.rollback`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await _rollback(
            request, body, db, current_user, await _enterprise_scope(db, current_user, enterprise_id)
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_VERSION_NOT_FOUND", 404))


# 业务意图：管理员将某企业品牌恢复默认。
@router.post("/enterprises/{enterprise_id}/branding/restore-default")
async def restore_admin_enterprise_branding(
    enterprise_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """管理员将某企业品牌恢复默认。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.restore_admin_enterprise_branding` + `_can_manage`。
    审计日志：`brand.restore_default`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_scope 获取 profile，供后续业务分支继续处理。
        profile = await _enterprise_scope(db, current_user, enterprise_id)
        # 调用 restore_default 完成当前阶段的外部交互或状态处理。
        # 缺失版本沿用现有冲突响应，不能把空值转换为整数。
        return await _restore(request, body, db, current_user, profile)
    except (BrandingError, TypeError, ValueError) as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc if isinstance(exc, BrandingError) else BrandingError("BRAND_VERSION_CONFLICT", 409))


# 业务意图：管理员分页查询某企业品牌版本。
@router.get("/enterprises/{enterprise_id}/branding/versions")
async def admin_enterprise_versions(
    enterprise_id: int,
    request: Request,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """管理员分页查询某企业品牌版本。

    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.admin_enterprise_versions` + `_can_read`。
    Args:
        page: 页码，默认 1。
        per_page: 每页条数，默认 20，上限 100。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            await list_versions(
                db, await _enterprise_scope(db, current_user, enterprise_id, write=False), page, per_page
            ),
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：列出企业品牌自定义域名。
@router.get("/enterprises/{enterprise_id}/brand-domains")
async def list_brand_domains(
    enterprise_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出企业品牌自定义域名。

    业务用途：管理登录页按 Host 解析品牌的域名。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.list_brand_domains` + `_can_read`。
    本接口不写 AuditService 审计日志。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_scope 完成当前阶段的外部交互或状态处理。
        await _enterprise_scope(db, current_user, enterprise_id, write=False)
        # 调用 list 获取 rows，供后续业务分支继续处理。
        rows = list(
            (
                await db.execute(
                    select(EnterpriseBrandDomain)
                    .where(EnterpriseBrandDomain.enterprise_id == enterprise_id)
                    .order_by(EnterpriseBrandDomain.id)
                )
            )
            .scalars()
            .all()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            [
                {
                    "id": row.id,
                    "host": row.host,
                    "status": row.status,
                    "verification_method": row.verification_method,
                    "verified_at": row.verified_at.isoformat() if row.verified_at else None,
                    "is_primary": row.is_primary,
                }
                for row in rows
            ],
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：登记企业品牌域名并下发校验令牌。
@router.post("/enterprises/{enterprise_id}/brand-domains")
async def post_brand_domain(
    enterprise_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """登记企业品牌域名并下发校验令牌。

    业务用途：新增待验证域名，默认验证方式 `dns_txt`。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.post_brand_domain` + `_can_manage`。
    审计日志：`brand.domain.create`。
    """
    # 自定义域名校验会绑定公开品牌解析，属于商业品牌定制操作。
    await require_components(db, ("branding.customization",))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_scope 获取 profile，供后续业务分支继续处理。
        profile = await _enterprise_scope(db, current_user, enterprise_id, create=True)
        # 调用 create_domain 获取 (domain, token)，供后续业务分支继续处理。
        domain, token = await create_domain(
            db,
            enterprise_id,
            str(body.get("host") or ""),
            str(body.get("verification_method") or "dns_txt"),
            current_user.id,
        )
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(db, current_user, "brand.domain.create", profile, {"domain_id": domain.id, "host": domain.host})
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return response(
            request,
            {
                "id": domain.id,
                "host": domain.host,
                "status": domain.status,
                "verification_method": domain.verification_method,
                "verification_token": token,
                "dns_name": f"_bustoken-brand.{domain.host}",
                "https_path": "/.well-known/bustoken-brand-verification",
            },
            status_code=201,
        )
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：校验企业品牌域名所有权。
@router.post("/enterprises/{enterprise_id}/brand-domains/{domain_id}/verify")
async def verify_brand_domain(
    enterprise_id: int,
    domain_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """校验企业品牌域名所有权。

    业务用途：提交校验令牌与证据，通过后才按 Host 解析品牌。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.verify_brand_domain` + `_can_manage`。
    审计日志：`brand.domain.verify`。
    """
    # 验证会使自定义域名生效；注销域名的恢复动作不经此接口。
    await require_components(db, ("branding.customization",))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_scope 获取 profile，供后续业务分支继续处理。
        profile = await _enterprise_scope(db, current_user, enterprise_id)
        # 调用 get 获取 domain，供后续业务分支继续处理。
        domain = await db.get(EnterpriseBrandDomain, domain_id, with_for_update=True, populate_existing=True)
        # 根据 domain is None or domain.enterprise_id != enterprise_id 选择对应业务分支。
        if domain is None or domain.enterprise_id != enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BrandingError("BRAND_SCOPE_FORBIDDEN", 403)
        # 调用 verify_domain 完成当前阶段的外部交互或状态处理。
        await verify_domain(
            domain,
            token=str(body.get("verification_token") or ""),
            verifier_proof=str(body.get("verifier_proof") or ""),
        )
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(db, current_user, "brand.domain.verify", profile, {"domain_id": domain.id})
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        await invalidate_brand_cache(profile, host=domain.host)
        return response(request, {"verified": True})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 业务意图：删除企业品牌域名。
@router.delete("/enterprises/{enterprise_id}/brand-domains/{domain_id}")
async def delete_brand_domain(
    enterprise_id: int,
    domain_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除企业品牌域名。

    业务用途：移除自定义域名绑定。
    鉴权方式：Bearer JWT（`get_current_user`）。
    所需权限：`function.delete_brand_domain` + `_can_manage`。
    审计日志：`brand.domain.delete`。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _enterprise_scope 获取 profile，供后续业务分支继续处理。
        profile = await _enterprise_scope(db, current_user, enterprise_id)
        # 调用 get 获取 domain，供后续业务分支继续处理。
        domain = await db.get(EnterpriseBrandDomain, domain_id, with_for_update=True, populate_existing=True)
        # 根据 domain is None or domain.enterprise_id != enterprise_id 选择对应业务分支。
        if domain is None or domain.enterprise_id != enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise BrandingError("BRAND_SCOPE_FORBIDDEN", 403)
        # 调用 delete 完成当前阶段的外部交互或状态处理。
        await db.delete(domain)
        # 调用 _audit 完成当前阶段的外部交互或状态处理。
        await _audit(db, current_user, "brand.domain.delete", profile, {"domain_id": domain_id})
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await commit(db)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        await invalidate_brand_cache(profile, host=domain.host)
        return response(request, {"deleted": True})
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except BrandingError as exc:
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await db.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _error(exc)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["router"]
