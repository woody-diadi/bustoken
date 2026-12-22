"""签名策略、部署授权状态和导入事务；不接入业务运行时门禁。"""

# 验签后才计算有效权益；完整替换与审计意图在同一数据库事务中提交。
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 licensing_service 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 licensing_service 使用标准接口完成其职责
import hashlib

# 装配 hmac 依赖，使 licensing_service 使用标准接口完成其职责
import hmac

# 装配 Any, cast 依赖，使 licensing_service 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 licensing_service 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import CursorResult, case, func, literal, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 人数、角色和组件授权互相独立，沿用现有平台数据与持久化审计。
from app.domains.platform.licensing_catalog import CATALOG_REVISION

# 复用共享边界 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import (
    LicenseVerifier,
    LicensingError,
    VerifiedLicense,
    canonical_json,
    get_community_policy,
    get_license_verifier,
)

# 复用共享边界 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import (
    LicenseVerification,
    LicensingImportInput,
    LicensingInstallationRead,
    LicensingPreviewRead,
    LicensingStatusRead,
)

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService


@dataclass(frozen=True)
class _Authorization:
    """一次观察所用的不可变权益；无效文件不会产生任何有效商业权益。"""

    # 完整载荷保留文件时效；失败保留原因而不是伪装成社区验证成功。
    verified: VerifiedLicense | None
    # 固定 components 的字段类型边界，供构造与后续校验保持一致
    components: tuple[str, ...]
    # 保存 error_code 的阶段状态，供 licensing_service 后续判断与输出复用
    error_code: str | None = None


async def count_enabled_users(db: AsyncSession, *, current_read: bool = False, adding_role: str | None = None) -> int:
    """统计部署启用账号，可包含即将启用的角色，固定抵扣一个有效管理员。"""
    # 不连接 Key/OAuth 或过滤企业状态，避免重复计数或缩小已确认的部署范围。
    # Core 表避免企业感知会话把全部署计数缩成当前企业。
    users = User.__table__.c
    # 仅实际存在的启用管理员抵扣一人；额外管理员照常计数，无管理员时不扣业务账号。
    administrator_allowance = (
        literal(1) if adding_role == "admin" else func.coalesce(func.max(case((users.role == "admin", 1), else_=0)), 0)
    )
    # 恢复唯一管理员不会占用业务名额；其他新增/恢复账号仍增加一人。
    statement = select(func.count(users.id) + int(adding_role is not None) - administrator_allowance).where(
        users.is_active.is_(True), users.deleted_at.is_(None)
    )
    # 写准入使用锁定当前读；普通查询保持只读且不占用户行锁。
    if current_read:
        # 经 statement.with_for_update 取得 statement，供 count_enabled_users 后续步骤使用
        statement = statement.with_for_update()
    # 把资源使用限定在 db.no_autoflush 内，退出时交还上下文管理器收尾
    with db.no_autoflush:
        # 在当前会话执行查询并保留 result，由后续步骤按返回形状提取结果
        result = await db.execute(statement)
    # 聚合错误不能回退成零人，也不提交调用方的未完成写入。
    return int(result.scalar_one())


async def _installation(db: AsyncSession, *, lock: bool = False) -> LicensingInstallation | None:
    """读取唯一部署行，必要时锁住导入版本；不会自动初始化。"""
    # populate_existing 避免旧 ORM 对象掩盖其他进程已提交的新版本。
    statement = (
        select(LicensingInstallation).where(LicensingInstallation.id == 1).execution_options(populate_existing=True)
    )
    # 依据 lock 区分处理路径，保证 _installation 只执行适用分支
    if lock:
        # 经 statement.with_for_update 取得 statement，供 _installation 后续步骤使用
        statement = statement.with_for_update()
    # 把资源使用限定在 db.no_autoflush 内，退出时交还上下文管理器收尾
    with db.no_autoflush:
        # 将 Await.scalar_one_or_none、db.execute、statement 交还调用方，作为 _installation 的处理结果
        return (await db.execute(statement)).scalar_one_or_none()


def _resolve(
    installation: LicensingInstallation | None,
    community: VerifiedLicense,
    verifier: LicenseVerifier,
    at: datetime,
) -> _Authorization:
    """从完整文件恢复当前权益，数据库摘要和修订列不能代替验签。"""
    # 无商业文件只使用已验签的内置策略，绝不从版名推导所有商业组件。
    if installation is None or installation.signed_document is None:
        # 将 _Authorization、community、tuple、sorted、community.paylo… 交还调用方，作为 _resolve 的处理结果
        return _Authorization(community, tuple(sorted(community.payload.components)))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 verifier.verify 取得 verified，供 _resolve 后续步骤使用
        verified = verifier.verify(
            installation.signed_document,
            kind="commercial_license",
            deployment_id=installation.deployment_id,
            at=at,
        )
        # 用 verified.payload.revision、installation.accepted_revision、verifie… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            verified.payload.revision != installation.accepted_revision
            or verified.digest != installation.document_digest
        ):
            # 终止 _resolve 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_STORED_STATE_INVALID")
        # 商业文件明确列出购买项，社区基线仍来自独立签名策略。
        components = tuple(sorted(set(community.payload.components) | set(verified.payload.components)))
        # 将 _Authorization、verified、components 交还调用方，作为 _resolve 的处理结果
        return _Authorization(verified, components)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except LicensingError as exc:
        # 失效/损坏必须可见，动作守卫据此拒绝新动作而管理入口仍可恢复。
        return _Authorization(None, (), exc.code)


async def get_licensing_status(
    db: AsyncSession,
    *,
    verifier: LicenseVerifier | None = None,
    at: datetime | None = None,
) -> LicensingStatusRead:
    """只读呈现实时人数、有效权益和守卫范围，不初始化部署。"""
    # 先验证社区上限来源；坏策略没有可编辑常量或免验签兜底值。
    verifier = verifier or get_license_verifier()
    # 保存 now 的阶段状态，供 get_licensing_status 后续判断与输出复用
    now = at or datetime.now(UTC)
    # 经 get_community_policy 取得 community，供 get_licensing_status 后续步骤使用
    community = get_community_policy(verifier, at=now)
    # 异步调用完成后保留 installation，供 get_licensing_status 后续步骤使用
    installation = await _installation(db)
    # 经 _resolve 取得 authorization，供 get_licensing_status 后续步骤使用
    authorization = _resolve(installation, community, verifier, now)
    # 异步调用完成后保留 user_count，供 get_licensing_status 后续步骤使用
    user_count = await count_enabled_users(db)
    # 保存 payload 的阶段状态，供 get_licensing_status 后续判断与输出复用
    payload = authorization.verified.payload if authorization.verified else None
    # 保存 verification 的阶段状态，供 get_licensing_status 后续判断与输出复用
    verification: LicenseVerification = "verified"
    # 依据 authorization.error_code 区分处理路径，保证 get_licensing_status 只执行适用分支
    if authorization.error_code:
        # 时效与结构/签名损坏分别呈现，便于管理员安排续期或恢复。
        verification_by_error: dict[str, LicenseVerification] = {
            "LICENSE_EXPIRED": "expired",
            "LICENSE_NOT_YET_VALID": "not_yet_valid",
        }
        # 经 verification_by_error.get 取得 verification，供 get_licensing_status 后续步骤使用
        verification = verification_by_error.get(authorization.error_code, "invalid")
    # 人数所需版本和当前有效授权单独展示，超限不静默改变授权来源。
    requires_commercial = user_count > community.payload.max_users
    # 将 LicensingStatusRead、CATALOG_REVISION、user_count、commu… 交还调用方，作为 get_licensing_status 的处理结果
    return LicensingStatusRead(
        catalog_revision=CATALOG_REVISION,
        user_count=user_count,
        community_user_limit=community.payload.max_users,
        commercial_license_required_by_people=requires_commercial,
        minimum_edition_by_people="commercial" if requires_commercial else "community",
        license_verification=verification,
        effective_edition=payload.edition if payload else None,
        authorized_user_limit=payload.max_users if payload else None,
        user_limit_exceeded=user_count > payload.max_users if payload else None,
        deployment_id=installation.deployment_id if installation else None,
        installation_version=installation.version if installation else 0,
        accepted_revision=installation.accepted_revision if installation else 0,
        license_source="commercial_license"
        if installation and installation.signed_document is not None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else "community_policy",
        license_id=payload.license_id if payload else None,
        license_revision=payload.revision if payload else 0,
        authorized_components=authorization.components,
        expires_at=payload.expires_at if payload else None,
        verification_error_code=authorization.error_code,
    )


async def initialize_installation(db: AsyncSession, *, user_id: int) -> LicensingInstallationRead:
    """显式创建部署标识；重试不会重新绑定已有部署。"""
    # 管理员接口不接收调用者自行指定的部署 ID。
    existing = await _installation(db)
    # 根据 existing 识别可提前完成的路径，避免继续执行后续步骤
    if existing:
        # 将 LicensingInstallationRead、existing.deployment_id、exis… 交还调用方，作为 initialize_installation 的处理结果
        return LicensingInstallationRead(deployment_id=existing.deployment_id, installation_version=existing.version)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 经 LicensingInstallation 取得 installation，供 initialize_installation 后续步骤使用
        installation = LicensingInstallation(id=1, deployment_id=uuid4().hex, accepted_revision=0, version=1)
        # 通过 db.add 维护 initialize_installation 的阶段集合，使后续成员处理基于最新状态
        db.add(installation)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 显式 privileged 避免审计辅助函数读取提交后过期的用户列。
        await AuditService.log(
            db,
            user_id=user_id,
            action="LICENSING_INITIALIZED",
            target_type="licensing_installation",
            target_id=1,
            is_privileged=True,
            detail={"deployment_id": installation.deployment_id},
        )
        # 经 LicensingInstallationRead 取得 result，供 initialize_installation 后续步骤使用
        result = LicensingInstallationRead(deployment_id=installation.deployment_id, installation_version=1)
        # 提交事务，使本次数据库变更生效
        await db.commit()
        # 将 result 交还调用方，作为 initialize_installation 的处理结果
        return result
    # 捕获此处列出的异常，按该分支的规则处理失败
    except IntegrityError:
        # 多进程同时初始化时唯一行获胜；不覆盖另一进程已提交的 ID。
        await db.rollback()
        # 异步调用完成后保留 existing，供 initialize_installation 后续步骤使用
        existing = await _installation(db)
        # 用 existing 守住此处前置约束，不满足合法路径时立即拒绝继续
        if existing is None:
            # 终止 initialize_installation 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 将 LicensingInstallationRead、existing.deployment_id、exis… 交还调用方，作为 initialize_installation 的处理结果
        return LicensingInstallationRead(deployment_id=existing.deployment_id, installation_version=existing.version)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 部署行与审计意图必须一起提交或一起回滚。
        await db.rollback()
        # 终止 initialize_installation 此条失败路径，将异常交给调用方决定后续处理
        raise


async def _preview(
    db: AsyncSession,
    installation: LicensingInstallation,
    document: str,
    verifier: LicenseVerifier,
    now: datetime,
    *,
    current_read: bool = False,
) -> tuple[LicensingPreviewRead, VerifiedLicense]:
    """计算完整替换的差异及绑定当前状态的预览摘要。"""
    # 验证签名/部署/时效，再检查部署级修订高水位，避免接受旧文件。
    community = get_community_policy(verifier, at=now)
    # 经 verifier.verify 取得 candidate，供 _preview 后续步骤使用
    candidate = verifier.verify(document, kind="commercial_license", deployment_id=installation.deployment_id, at=now)
    # 用 candidate.payload.revision、installation.accepted_revision 守住此处前置约束，不满足合法路径时立即拒绝继续
    if candidate.payload.revision <= installation.accepted_revision:
        # 终止 _preview 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_REVISION_REPLAY", 409)
    # 经 _resolve 取得 current，供 _preview 后续步骤使用
    current = _resolve(installation, community, verifier, now)
    # 经 set 取得 before，供 _preview 后续步骤使用
    before = set(current.components)
    # 保存 after 的阶段状态，供 _preview 后续判断与输出复用
    after = set(community.payload.components) | set(candidate.payload.components)
    # 导入在部署锁内重读人数，避免身份认证快照掩盖别的 worker 的写入。
    user_count = await count_enabled_users(db, current_read=current_read)
    # 经 LicensingPreviewRead 取得 preview，供 _preview 后续步骤使用
    preview = LicensingPreviewRead(
        deployment_id=installation.deployment_id,
        installation_version=installation.version,
        license_id=candidate.payload.license_id,
        revision=candidate.payload.revision,
        document_digest=candidate.digest,
        previous_user_limit=current.verified.payload.max_users if current.verified else None,
        authorized_user_limit=candidate.payload.max_users,
        user_count=user_count,
        user_limit_exceeded=user_count > candidate.payload.max_users,
        added_components=tuple(sorted(after - before)),
        removed_components=tuple(sorted(before - after)),
        retained_components=tuple(sorted(before & after)),
        expires_at=candidate.payload.expires_at,
    )
    # 绑定内置策略摘要；预览后更换文件、人数或旧授权都需重新审阅。
    digest = hashlib.sha256(
        canonical_json({"preview": preview.model_dump(), "community_digest": community.digest})
    ).hexdigest()
    # 将 candidate、preview.model_copy、digest 交还调用方，作为 _preview 的处理结果
    return preview.model_copy(update={"preview_hash": digest}), candidate


async def preview_license(
    db: AsyncSession, document: str, *, verifier: LicenseVerifier | None = None
) -> LicensingPreviewRead:
    """验证待导入文件并预览权益变化，不改变当前授权或修订。"""
    # 新部署必须显式初始化，查询和预览都不偷偷生成持久化标识。
    installation = await _installation(db)
    # 用 installation 守住此处前置约束，不满足合法路径时立即拒绝继续
    if installation is None:
        # 终止 preview_license 此条失败路径，将异常交给调用方决定后续处理
        raise LicensingError("LICENSE_INSTALLATION_REQUIRED", 409)
    # 异步调用完成后保留 (preview, _)，供 preview_license 后续步骤使用
    preview, _ = await _preview(db, installation, document, verifier or get_license_verifier(), datetime.now(UTC))
    # 将 preview 交还调用方，作为 preview_license 的处理结果
    return preview


async def import_license(
    db: AsyncSession,
    body: LicensingImportInput,
    *,
    user_id: int,
    verifier: LicenseVerifier | None = None,
) -> LicensingStatusRead:
    """将已预览的完整签名文件原子替换，并记录审计意图。"""
    # 验证器仅含公钥，不允许导入入口添加信任根。
    verifier = verifier or get_license_verifier()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 异步调用完成后保留 installation，供 import_license 后续步骤使用
        installation = await _installation(db, lock=True)
        # 用 installation 守住此处前置约束，不满足合法路径时立即拒绝继续
        if installation is None:
            # 终止 import_license 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_INSTALLATION_REQUIRED", 409)
        # 用 installation.version、body.expected_version 守住此处前置约束，不满足合法路径时立即拒绝继续
        if installation.version != body.expected_version:
            # 终止 import_license 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_STATE_CONFLICT", 409)
        # 与用户准入共用部署锁，预览摘要必须绑定导入时的当前人数。
        preview, candidate = await _preview(
            db, installation, body.document, verifier, datetime.now(UTC), current_read=True
        )
        # 用 hmac.compare_digest、preview.preview_hash、body.preview_hash 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not hmac.compare_digest(preview.preview_hash, body.preview_hash):
            # 终止 import_license 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_PREVIEW_STALE", 409)
        # CAS 覆盖不提供行锁的测试数据库；文件、摘要和修订不能分开更新。
        result = cast(
            CursorResult[Any],
            await db.execute(
                update(LicensingInstallation)
                .where(LicensingInstallation.id == 1, LicensingInstallation.version == body.expected_version)
                .values(
                    signed_document=body.document,
                    document_digest=candidate.digest,
                    accepted_revision=candidate.payload.revision,
                    version=body.expected_version + 1,
                )
            ),
        )
        # 用 result.rowcount 守住此处前置约束，不满足合法路径时立即拒绝继续
        if result.rowcount != 1:
            # 终止 import_license 此条失败路径，将异常交给调用方决定后续处理
            raise LicensingError("LICENSE_STATE_CONFLICT", 409)
        # 只审计修订、摘要及变化集合；原始文件和私钥不进入日志。
        await AuditService.log(
            db,
            user_id=user_id,
            action="LICENSE_IMPORTED",
            target_type="licensing_installation",
            target_id=1,
            is_privileged=True,
            detail={
                "deployment_id": preview.deployment_id,
                "license_id": preview.license_id,
                "revision": preview.revision,
                "document_digest": preview.document_digest,
                "added_components": preview.added_components,
                "removed_components": preview.removed_components,
                "authorized_user_limit": preview.authorized_user_limit,
            },
        )
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 任意验签、并发或审计失败都保留原来的完整授权快照。
        await db.rollback()
        # 终止 import_license 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 提交后重新读取当前状态，不同步访问可能过期的 ORM 字段。
    return await get_licensing_status(db, verifier=verifier)
