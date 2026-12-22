"""商业授权管理入口；部署人数、初始化、预览与导入只向管理员开放。"""

# HTTP 入口复用既有认证、管理员权限和国际化响应。
from fastapi import APIRouter, Depends, Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user, get_request_language, require_admin

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.platform.licensing_catalog，避免在本模块复制其规则
from app.domains.platform.licensing_catalog import get_catalog

# 复用共享边界 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicenseVerifier, LicensingError, get_license_verifier

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import (
    LicensingCapabilitiesRead,
    LicensingCatalogRead,
    LicensingDocumentInput,
    LicensingEnvelope,
    LicensingImportInput,
    LicensingInstallationRead,
    LicensingPreviewRead,
    LicensingStatusRead,
)

# 非管理员只读动作状态不包含跨企业人数，实际写入仍执行统一守卫。
from app.domains.platform.services.licensing_enforcement import get_licensing_capabilities

# 复用共享边界 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import (
    get_licensing_status,
    import_license,
    initialize_installation,
    preview_license,
)


# 独立命名空间避免混入用户角色 capabilities 或供应商订阅 API。
router = APIRouter(prefix="/api/v1/licensing", tags=["Commercial Licensing"])


@router.get("/components", response_model=LicensingEnvelope[LicensingCatalogRead])
async def list_licensing_components(current_user: User = Depends(get_current_user)) -> JSONResponse:
    """向已登录用户提供确认后的功能目录，不包含人数或客户有效权益。"""
    # confirmed 仅表示目录归属获确认，商业权益仍需读取验签后的客户授权。
    return success(data=get_catalog().model_dump(mode="json"), message_key="COMMON_SUCCESS")


@router.get("/status", response_model=LicensingEnvelope[LicensingStatusRead])
async def read_licensing_status(
    request: Request,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    verifier: LicenseVerifier = Depends(get_license_verifier),
) -> JSONResponse:
    """仅平台管理员可读取部署级人数；企业主和其他角色不可获取跨企业统计。"""
    # 角色边界先于全部署聚合；不接受 enterprise_id 参数缩小门槛计算范围。
    try:
        # 异步调用完成后保留 status，供 read_licensing_status 后续步骤使用
        status = await get_licensing_status(db, verifier=verifier)
        # 返回实际守卫范围，不能据此推断其余商业组件已接入。
        return success(data=status.model_dump(mode="json"), message_key="COMMON_SUCCESS")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except LicensingError as exc:
        # 仅回显稳定错误码，文件载荷不会进入错误响应。
        return error(exc.code, code=exc.status_code, lang=get_request_language(request), data={"reason_code": exc.code})


@router.get("/capabilities", response_model=LicensingEnvelope[LicensingCapabilitiesRead])
async def read_licensing_capabilities(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> JSONResponse:
    """读取有限动作的准入结果，不暴露人数或提升角色和租户权限。"""
    # 查询不会创建部署行、产生审计或变更业务状态。
    result = await get_licensing_capabilities(db)
    # 将 success、result.model_dump 交还调用方，作为 read_licensing_capabilities 的处理结果
    return success(data=result.model_dump(mode="json"), message_key="COMMON_SUCCESS")


@router.post("/installation", response_model=LicensingEnvelope[LicensingInstallationRead])
async def initialize_licensing_installation(
    current_user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> JSONResponse:
    """平台管理员显式初始化部署标识，重试保持标识稳定。"""
    # 初始化只产生供签发者使用的绑定信息，不签发或激活商业功能。
    result = await initialize_installation(db, user_id=current_user.id)
    # 将 success、result.model_dump 交还调用方，作为 initialize_licensing_installation 的处理结果
    return success(data=result.model_dump(mode="json"), message_key="COMMON_SUCCESS")


@router.post("/preview", response_model=LicensingEnvelope[LicensingPreviewRead])
async def preview_licensing_document(
    request: Request,
    body: LicensingDocumentInput,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    verifier: LicenseVerifier = Depends(get_license_verifier),
) -> JSONResponse:
    """仅管理员预览完整文件的有效范围和替换差异，不写授权状态。"""
    # 前端不解密或决定权益；所有预览语义来自服务端验签。
    try:
        # 异步调用完成后保留 result，供 preview_licensing_document 后续步骤使用
        result = await preview_license(db, body.document, verifier=verifier)
        # 将 success、result.model_dump 交还调用方，作为 preview_licensing_document 的处理结果
        return success(data=result.model_dump(mode="json"), message_key="COMMON_SUCCESS")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except LicensingError as exc:
        # 将 error、exc.code、exc.status_code、get_request_language、r… 交还调用方，作为 preview_licensing_document 的处理结果
        return error(exc.code, code=exc.status_code, lang=get_request_language(request), data={"reason_code": exc.code})


@router.post("/import", response_model=LicensingEnvelope[LicensingStatusRead])
async def import_licensing_document(
    request: Request,
    body: LicensingImportInput,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    verifier: LicenseVerifier = Depends(get_license_verifier),
) -> JSONResponse:
    """仅管理员提交已预览的完整签名文件，原子更新状态与审计。"""
    # 版本及预览摘要都由服务层重新核对，不能相信客户端计算的权益。
    try:
        # 异步调用完成后保留 result，供 import_licensing_document 后续步骤使用
        result = await import_license(db, body, user_id=current_user.id, verifier=verifier)
        # 将 success、result.model_dump 交还调用方，作为 import_licensing_document 的处理结果
        return success(data=result.model_dump(mode="json"), message_key="COMMON_SUCCESS")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except LicensingError as exc:
        # 将 error、exc.code、exc.status_code、get_request_language、r… 交还调用方，作为 import_licensing_document 的处理结果
        return error(exc.code, code=exc.status_code, lang=get_request_language(request), data={"reason_code": exc.code})
