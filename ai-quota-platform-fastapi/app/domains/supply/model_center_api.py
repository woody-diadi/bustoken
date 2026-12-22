"""Enterprise account capability evidence and explicit operator confirmation."""

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.platform.permission_catalog，避免在本模块复制其规则
from app.domains.platform.permission_catalog import role_has_capability

# 复用共享边界 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import _enterprise_id, _is_configuration_manager, _public, _response

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel


# 经 APIRouter 取得 router，供 model_center_api 后续步骤使用
router = APIRouter(prefix="/api/v1", tags=["Account model capabilities"])


# 定义函数 write_scope，接收 user, requested
def write_scope(user, requested=None):
    # 用 _is_configuration_manager、user 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not _is_configuration_manager(user):
        # 终止 write_scope 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(403, "ENTERPRISE_BUSINESS_READ_ONLY")
    # 将 _enterprise_id、user、requested 交还调用方，作为 write_scope 的处理结果
    return _enterprise_id(user, requested)


# 定义异步函数 bindings，接收 request, enterprise_id, provider_id, offset, limit, db…
@router.get("/account-model-bindings")
async def bindings(
    request: Request,
    enterprise_id: int | None = None,
    provider_id: int | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    # 经 _enterprise_id 取得 owner，供 bindings 后续步骤使用
    owner = _enterprise_id(user, enterprise_id)
    # 用 role_has_capability、user.role 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not (role_has_capability(user.role, "supply:read") or role_has_capability(user.role, "supply:manage")):
        # 终止 bindings 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(403, "auth_permission_denied")
    # 经 select(…).join(…).join(…).where 取得 stmt，供 bindings 后续步骤使用
    stmt = (
        select(ProviderAccountModel, ProviderAccount, Provider)
        .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
        .join(Provider, Provider.id == ProviderAccount.provider_id)
        .where(
            ProviderAccountModel.enterprise_id == owner,
            ProviderAccount.enterprise_id == owner,
            Provider.enterprise_id == owner,
        )
    )
    # 依据 provider_id 区分处理路径，保证 bindings 只执行适用分支
    if provider_id is not None:
        # 经 stmt.where 取得 stmt，供 bindings 后续步骤使用
        stmt = stmt.where(Provider.id == provider_id)
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (await db.execute(stmt.order_by(ProviderAccountModel.id).offset(offset).limit(limit))).all()
    # 将 _response、request、account.account_label、provider.id、p… 交还调用方，作为 bindings 的处理结果
    return _response(
        request,
        [
            {
                **_public(binding),
                "account_name": account.account_label,
                "provider_id": provider.id,
                "provider_name": provider.name,
                "endpoint": account.base_url or provider.api_base_url,
                "identity_current": binding.endpoint_identity == binding_endpoint_identity(account, provider),
            }
            for binding, account, provider in rows
        ],
    )


# 定义异步函数 provider_bindings，接收 provider_id, request, enterprise_id, db, user
@router.get("/providers/{provider_id}/account-models")
async def provider_bindings(
    provider_id: int,
    request: Request,
    enterprise_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    # 将 bindings、request、enterprise_id、provider_id、db 交还调用方，作为 provider_bindings 的处理结果
    return await bindings(request, enterprise_id, provider_id, 0, 500, db, user)


# 定义异步函数 manual_binding，接收 account_id, request, body, db, user
@router.post("/provider-accounts/{account_id}/models/manual")
async def manual_binding(
    account_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    # 经 write_scope 取得 owner，供 manual_binding 后续步骤使用
    owner = write_scope(user, body.get("enterprise_id"))
    # 异步调用完成后保留 account，供 manual_binding 后续步骤使用
    account = await db.get(ProviderAccount, account_id)
    # 用 account、account.enterprise_id、owner 守住此处前置约束，不满足合法路径时立即拒绝继续
    if account is None or account.enterprise_id != owner:
        # 终止 manual_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "account_not_found")
    # 经 body.get 取得 remote，供 manual_binding 后续步骤使用
    remote = body.get("remote_model_id")
    # 用 isinstance、remote、str、remote.strip、len 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(remote, str) or not remote.strip() or len(remote) > 255:
        # 终止 manual_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(422, "remote_model_id_required")
    # 异步调用完成后保留 provider，供 manual_binding 后续步骤使用
    provider = await db.get(Provider, account.provider_id)
    # 用 provider、provider.enterprise_id、owner 守住此处前置约束，不满足合法路径时立即拒绝继续
    if provider is None or provider.enterprise_id != owner:
        # 终止 manual_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "provider_not_found")
    # 异步调用完成后保留 model，供 manual_binding 后续步骤使用
    model = await db.scalar(
        select(ProviderModel).where(ProviderModel.provider_id == provider.id, ProviderModel.model_name == remote)
    )
    # 依据 model 区分处理路径，保证 manual_binding 只执行适用分支
    if model is None:
        # 经 ProviderModel 取得 model，供 manual_binding 后续步骤使用
        model = ProviderModel(provider_id=provider.id, model_name=remote)
        # 通过 db.add 维护 manual_binding 的阶段集合，使后续成员处理基于最新状态
        db.add(model)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
    # 异步调用完成后保留 binding，供 manual_binding 后续步骤使用
    binding = await db.scalar(
        select(ProviderAccountModel).where(
            ProviderAccountModel.provider_account_id == account.id, ProviderAccountModel.remote_model_id == remote
        )
    )
    # 依据 binding 区分处理路径，保证 manual_binding 只执行适用分支
    if binding is None:
        # 经 ProviderAccountModel 取得 binding，供 manual_binding 后续步骤使用
        binding = ProviderAccountModel(
            enterprise_id=owner,
            provider_id=provider.id,
            provider_account_id=account.id,
            provider_model_id=model.id,
            remote_model_id=remote,
            endpoint_identity=binding_endpoint_identity(account, provider),
            is_active=False,
            is_manually_disabled=False,
            discovery_status="pending_review",
            discovery_evidence={"kind": "manual_declaration", "verified": False},
        )
        # 通过 db.add 维护 manual_binding 的阶段集合，使后续成员处理基于最新状态
        db.add(binding)
    # 依据 binding.endpoint_identity、binding_endpoint_identity、account、prov… 区分处理路径，保证 manual_binding 只执行适用分支
    elif binding.endpoint_identity != binding_endpoint_identity(account, provider):
        # 经 binding_endpoint_identity 取得 binding.endpoint_identity，供 manual_binding 后续步骤使用
        binding.endpoint_identity = binding_endpoint_identity(account, provider)
        # 保存 binding.is_active 的阶段状态，供 manual_binding 后续判断与输出复用
        binding.is_active = False
        # 保存 binding.discovery_status 的阶段状态，供 manual_binding 后续判断与输出复用
        binding.discovery_status = "disabled" if binding.is_manually_disabled else "pending_review"
        # 为 manual_binding 固定 binding.discovery_evidence 的成员与顺序，后续处理以此集合为边界
        binding.discovery_evidence = {"kind": "manual_declaration", "verified": False}
    # 提交事务，使本次数据库变更生效
    await db.commit()
    # 将 _response、request、_public、binding 交还调用方，作为 manual_binding 的处理结果
    return _response(request, _public(binding))


# 定义异步函数 confirm_binding，接收 binding_id, request, body, db, user
@router.put("/account-model-bindings/{binding_id}")
async def confirm_binding(
    binding_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    # 经 write_scope 取得 owner，供 confirm_binding 后续步骤使用
    owner = write_scope(user, body.get("enterprise_id"))
    # 异步调用完成后保留 binding，供 confirm_binding 后续步骤使用
    binding = await db.scalar(
        select(ProviderAccountModel)
        .where(ProviderAccountModel.id == binding_id, ProviderAccountModel.enterprise_id == owner)
        .with_for_update()
    )
    # 用 binding 守住此处前置约束，不满足合法路径时立即拒绝继续
    if binding is None:
        # 终止 confirm_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "binding_not_found")
    # 异步调用完成后保留 account，供 confirm_binding 后续步骤使用
    account = await db.get(ProviderAccount, binding.provider_account_id)
    # 用 account、account.enterprise_id、owner 守住此处前置约束，不满足合法路径时立即拒绝继续
    if account is None or account.enterprise_id != owner:
        # 终止 confirm_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "account_not_found")
    # 异步调用完成后保留 provider，供 confirm_binding 后续步骤使用
    provider = await db.get(Provider, account.provider_id)
    # 用 provider、provider.enterprise_id、owner 守住此处前置约束，不满足合法路径时立即拒绝继续
    if provider is None or provider.enterprise_id != owner:
        # 终止 confirm_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "provider_not_found")
    # 经 body.get 取得 enabled，供 confirm_binding 后续步骤使用
    enabled = body.get("enabled")
    # 用 isinstance、enabled、bool 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(enabled, bool):
        # 终止 confirm_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(422, "enabled_boolean_required")
    # 经 binding_endpoint_identity 取得 current，供 confirm_binding 后续步骤使用
    current = binding_endpoint_identity(account, provider)
    # 用 enabled、binding.endpoint_identity、current 守住此处前置约束，不满足合法路径时立即拒绝继续
    if enabled and binding.endpoint_identity != current:
        # 终止 confirm_binding 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "binding_identity_changed_rediscover_required")
    # 保存 binding.is_active 的阶段状态，供 confirm_binding 后续判断与输出复用
    binding.is_active = enabled
    # 保存 binding.is_manually_disabled 的阶段状态，供 confirm_binding 后续判断与输出复用
    binding.is_manually_disabled = not enabled
    # 保存 binding.discovery_status 的阶段状态，供 confirm_binding 后续判断与输出复用
    binding.discovery_status = "available" if enabled else "disabled"
    # 为 confirm_binding 固定 binding.discovery_evidence 的成员与顺序，后续处理以此集合为边界
    binding.discovery_evidence = {**(binding.discovery_evidence or {}), "confirmed_by_user_id": user.id}
    # 提交事务，使本次数据库变更生效
    await db.commit()
    # 将 _response、request、_public、binding 交还调用方，作为 confirm_binding 的处理结果
    return _response(request, _public(binding))
