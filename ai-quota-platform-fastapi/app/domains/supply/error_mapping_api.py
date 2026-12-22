"""Owner-only CRUD and previews for provider error message mappings."""

# 控制面始终以登录企业为边界，平台管理员和其他企业角色也不能使用这组接口。
from __future__ import annotations

# 装配 Any, Literal 依赖，使 error_mapping_api 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, HTTPException, Query

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, field_validator

# 装配 re2 依赖，使 error_mapping_api 使用标准接口完成其职责
import re2

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_enterprise_owner

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import created, success

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import commit, public_model

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import utc_naive_now

# 复用共享边界 app.domains.platform.models，避免在本模块复制其规则
from app.domains.platform.models import User

# 复用共享边界 app.domains.supply.error_mapping，避免在本模块复制其规则
from app.domains.supply.error_mapping import MAX_RULES, MessageRule, ResponseErrorMapper, compile_pattern

# 规则写入成功后立即失效共享缓存，同时撤销旧回源任务的缓存发布资格。
from app.domains.supply.error_mapping_cache import invalidate_mapper

# 复用共享边界 app.domains.supply.error_mapping_models，避免在本模块复制其规则
from app.domains.supply.error_mapping_models import ProviderErrorMapping

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider


# 全部操作（含列表、供应商选项和预览）使用同一个企业主依赖。
router = APIRouter(prefix="/api/v1/provider-error-mappings", tags=["Provider error mappings"])


class MappingInput(BaseModel):
    """Editable fields only; callers cannot assign enterprise, code, type or status."""

    # 拒绝未声明字段，避免客户端误以为可以配置 code/type/status。
    model_config = ConfigDict(extra="forbid", strict=True)
    # 经 Field 取得 provider_id，供 error_mapping_api 后续步骤使用
    provider_id: int = Field(gt=0)
    # 经 Field 取得 name，供 error_mapping_api 后续步骤使用
    name: str = Field(min_length=1, max_length=128)
    # 固定 match_type 的字段类型边界，供构造与后续校验保持一致
    match_type: Literal["exact", "regex"]
    # 经 Field 取得 pattern，供 error_mapping_api 后续步骤使用
    pattern: str = Field(min_length=1, max_length=1024)
    # 经 Field 取得 replacement，供 error_mapping_api 后续步骤使用
    replacement: str = Field(min_length=1, max_length=8192)
    # 经 Field 取得 priority，供 error_mapping_api 后续步骤使用
    priority: int = Field(default=0, ge=0, le=1000)
    # 保存 enabled 的阶段状态，供 error_mapping_api 后续判断与输出复用
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def meaningful_name(cls, value: str) -> str:
        """Keep empty labels out of the configuration list."""
        # 仅规范化规则名称，完全匹配文案和替换文案保留原始空格。
        if not value.strip():
            # 终止 meaningful_name 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("name must not be blank")
        # 将 value.strip 交还调用方，作为 meaningful_name 的处理结果
        return value.strip()


class MappingPreview(MappingInput):
    """Test a draft without saving or contacting an upstream provider."""

    # 预览只输入 message，不借此运行任意请求或供应商接口。
    message: str = Field(max_length=65536)


def _enterprise(user: User) -> int:
    """Reject owner identities missing a concrete enterprise."""
    # 防止异常身份落入 NULL 企业查询而获得宽泛配置范围。
    if type(user.enterprise_id) is not int or user.enterprise_id <= 0:
        # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(403, "enterprise_scope_missing")
    # 将 user.enterprise_id 交还调用方，作为 _enterprise 的处理结果
    return user.enterprise_id


async def _provider(db: AsyncSession, enterprise_id: int, provider_id: int, *, lock: bool = False) -> Provider:
    """Look up the selected provider within the owner's enterprise."""
    # 返回同一 404 不泄露其他企业供应商是否存在；创建时加锁保护规则数量上限。
    query = select(Provider).where(Provider.id == provider_id, Provider.enterprise_id == enterprise_id)
    # 异步调用完成后保留 row，供 _provider 后续步骤使用
    row = await db.scalar(query.with_for_update() if lock else query)
    # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
    if row is None:
        # 终止 _provider 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "provider_not_found")
    # 将 row 交还调用方，作为 _provider 的处理结果
    return row


def _validate_pattern(body: MappingInput) -> Any:
    """Reject unsupported or invalid regex before writing a rule."""
    # 与线上使用同一个引擎；RE2 不支持的回溯引用、前后查找不会保存为失效配置。
    if body.match_type == "regex":
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将 compile_pattern、body.pattern 交还调用方，作为 _validate_pattern 的处理结果
            return compile_pattern(body.pattern)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except re2.error:
            # 终止 _validate_pattern 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(400, "ERROR_MAPPING_INVALID_REGEX") from None
    # 将 此分支约定的值 交还调用方，作为 _validate_pattern 的处理结果
    return None


@router.get("/providers")
async def error_mapping_providers(
    db: AsyncSession = Depends(get_db), user: User = Depends(require_enterprise_owner)
) -> JSONResponse:
    """List provider identities only, scoped to the owner."""
    # 不返回供应商配置、凭据或其他企业的名称。
    rows = (
        await db.execute(
            select(Provider.id, Provider.name)
            .where(Provider.enterprise_id == _enterprise(user))
            .order_by(Provider.name, Provider.id)
        )
    ).all()
    # 将 success、row.id、row.name、rows 交还调用方，作为 error_mapping_providers 的处理结果
    return success(data={"items": [{"id": row.id, "name": row.name} for row in rows]})


@router.get("")
async def list_error_mappings(
    provider_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_enterprise_owner),
) -> JSONResponse:
    """Page rules in the same deterministic order used by live matching."""
    # 身份不能被 query 中的企业 ID 覆盖；删除的规则对管理页和运行时都不可见。
    conditions = [ProviderErrorMapping.enterprise_id == _enterprise(user), ProviderErrorMapping.deleted_at.is_(None)]
    # 依据 provider_id 区分处理路径，保证 list_error_mappings 只执行适用分支
    if provider_id is not None:
        # 等待 _provider 完成 list_error_mappings 此阶段的边界操作
        await _provider(db, _enterprise(user), provider_id)
        # 通过 conditions.append 维护 list_error_mappings 的阶段集合，使后续成员处理基于最新状态
        conditions.append(ProviderErrorMapping.provider_id == provider_id)
    # 异步调用完成后保留 total，供 list_error_mappings 后续步骤使用
    total = await db.scalar(select(func.count()).select_from(ProviderErrorMapping).where(*conditions))
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (
        await db.scalars(
            select(ProviderErrorMapping)
            .where(*conditions)
            .order_by(ProviderErrorMapping.priority.desc(), ProviderErrorMapping.id)
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
    ).all()
    # 将 success、total、page、per_page、public_model 交还调用方，作为 list_error_mappings 的处理结果
    return success(
        data={
            "items": [public_model(row, hidden={"provider_scope_key", "deleted_at"}) for row in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
        }
    )


@router.post("/preview")
async def preview_error_mapping(
    body: MappingPreview,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_enterprise_owner),
) -> JSONResponse:
    """Preview this draft's complete message replacement within an authorized provider."""
    # 草稿预览也校验供应商所属企业，不提供跨企业规则试探入口。
    await _provider(db, _enterprise(user), body.provider_id)
    # 经 MessageRule 取得 rule，供 preview_error_mapping 后续步骤使用
    rule = MessageRule(0, body.match_type, body.pattern, body.replacement, _validate_pattern(body))
    # 经 ResponseErrorMapper 取得 mapper，供 preview_error_mapping 后续步骤使用
    mapper = ResponseErrorMapper(_enterprise(user), body.provider_id, (rule,) if body.enabled else ())
    # 经 mapper.apply 取得 (value, matches)，供 preview_error_mapping 后续步骤使用
    value, matches = mapper.apply({"error": {"message": body.message}})
    # 将 success、body.message、bool、matches、value 交还调用方，作为 preview_error_mapping 的处理结果
    return success(
        data={"matched": bool(matches), "original_message": body.message, "message": value["error"]["message"]}
    )


@router.post("")
async def create_error_mapping(
    body: MappingInput,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_enterprise_owner),
) -> JSONResponse:
    """Create a bounded rule without modifying provider or billing configuration."""
    # 同供应商加锁，避免并发创建绕过最多 100 条规则的上限。
    enterprise_id = _enterprise(user)
    # 异步调用完成后保留 provider，供 create_error_mapping 后续步骤使用
    provider = await _provider(db, enterprise_id, body.provider_id, lock=True)
    # 调用 _validate_pattern 完成 create_error_mapping 此阶段的边界操作
    _validate_pattern(body)
    # 异步调用完成后保留 count，供 create_error_mapping 后续步骤使用
    count = await db.scalar(
        select(func.count())
        .select_from(ProviderErrorMapping)
        .where(
            ProviderErrorMapping.enterprise_id == enterprise_id,
            ProviderErrorMapping.provider_id == body.provider_id,
            ProviderErrorMapping.deleted_at.is_(None),
        )
    )
    # 用 MAX_RULES、count 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (count or 0) >= MAX_RULES:
        # 终止 create_error_mapping 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "ERROR_MAPPING_LIMIT_REACHED")
    # 经 ProviderErrorMapping 取得 row，供 create_error_mapping 后续步骤使用
    row = ProviderErrorMapping(**body.model_dump(), enterprise_id=enterprise_id, provider_scope_key=provider.scope_key)
    # 通过 db.add 维护 create_error_mapping 的阶段集合，使后续成员处理基于最新状态
    db.add(row)
    # 等待 commit 完成 create_error_mapping 此阶段的边界操作
    await commit(db, row)
    # 等待 invalidate_mapper 完成 create_error_mapping 此阶段的边界操作
    await invalidate_mapper(enterprise_id, body.provider_id)
    # 使用统一创建助手，使 HTTP 状态和响应信封保持一致。
    return created(data=public_model(row, hidden={"provider_scope_key", "deleted_at"}))


@router.put("/{rule_id}")
async def update_error_mapping(
    rule_id: int,
    body: MappingInput,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_enterprise_owner),
) -> JSONResponse:
    """Update one owned rule, keeping its provider identity stable."""
    # 调整规则内容不改变所属供应商；迁移到另一供应商必须显式新建。
    row = await _owned_rule(db, _enterprise(user), rule_id)
    # 用 row.provider_id、body.provider_id 守住此处前置约束，不满足合法路径时立即拒绝继续
    if row.provider_id != body.provider_id:
        # 终止 update_error_mapping 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400, "ERROR_MAPPING_PROVIDER_IMMUTABLE")
    # 调用 _validate_pattern 完成 update_error_mapping 此阶段的边界操作
    _validate_pattern(body)
    # 逐轮处理 body.model_dump(…).items、body.model_dump，使 update_error_mapping 按声明的范围推进
    for key, value in body.model_dump().items():
        # 调用 setattr 完成 update_error_mapping 此阶段的边界操作
        setattr(row, key, value)
    # 等待 commit 完成 update_error_mapping 此阶段的边界操作
    await commit(db, row)
    # 等待 invalidate_mapper 完成 update_error_mapping 此阶段的边界操作
    await invalidate_mapper(_enterprise(user), body.provider_id)
    # 将 success、public_model、row 交还调用方，作为 update_error_mapping 的处理结果
    return success(data=public_model(row, hidden={"provider_scope_key", "deleted_at"}))


async def _owned_rule(db: AsyncSession, enterprise_id: int, rule_id: int) -> ProviderErrorMapping:
    """Resolve and lock an active rule without exposing other tenants."""
    # 所有写入先按企业限定，URL ID 不能突破租户边界。
    row = await db.scalar(
        select(ProviderErrorMapping)
        .where(
            ProviderErrorMapping.id == rule_id,
            ProviderErrorMapping.enterprise_id == enterprise_id,
            ProviderErrorMapping.deleted_at.is_(None),
        )
        .with_for_update()
    )
    # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
    if row is None:
        # 终止 _owned_rule 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "ERROR_MAPPING_NOT_FOUND")
    # 将 row 交还调用方，作为 _owned_rule 的处理结果
    return row


@router.delete("/{rule_id}")
async def delete_error_mapping(
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_enterprise_owner),
) -> JSONResponse:
    """Remove a rule using the configured deletion policy; recorded responses remain historical facts."""
    # 历史记录保存当时的两个响应，不根据后来删除或修改的规则重新计算。
    row = await _owned_rule(db, _enterprise(user), rule_id)
    # 删除前保存归属，物理删除或提交后不再访问已过期的 ORM 对象。
    provider_id = row.provider_id
    # 依据 settings.DELETE_MODE 区分处理路径，保证 delete_error_mapping 只执行适用分支
    if settings.DELETE_MODE == "logical":
        # 经 utc_naive_now 取得 row.deleted_at，供 delete_error_mapping 后续步骤使用
        row.deleted_at = utc_naive_now()
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 db.delete 完成 delete_error_mapping 此阶段的边界操作
        await db.delete(row)
    # 提交事务，使本次数据库变更生效
    await db.commit()
    # 等待 invalidate_mapper 完成 delete_error_mapping 此阶段的边界操作
    await invalidate_mapper(_enterprise(user), provider_id)
    # 将 success 交还调用方，作为 delete_error_mapping 的处理结果
    return success(data={"deleted": True})
