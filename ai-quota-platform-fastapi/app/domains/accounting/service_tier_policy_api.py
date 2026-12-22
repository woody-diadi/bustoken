"""Administrative policy editing and read-only candidate simulation."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 logging 依赖，使 service_tier_policy_api 使用标准接口完成其职责
import logging

# 装配 Any, Literal 依赖，使 service_tier_policy_api 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Depends, HTTPException, Query

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import require_admin_or_enterprise_owner

# 复用共享边界 app.core.response，避免在本模块复制其规则
from app.core.response import error, success

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection, ModelCollectionSource

# 复用共享边界 app.domains.accounting.service_tier_policy，避免在本模块复制其规则
from app.domains.accounting.service_tier_policy import (
    CONFIG_KEY,
    PolicySnapshot,
    PolicyWrite,
    evaluate_policy,
    failed_policy_snapshot,
    parse_client_tier,
    snapshot_from_config,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import upstream_model_name

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel


# 经 logging.getLogger 取得 logger，供 service_tier_policy_api 后续步骤使用
logger = logging.getLogger(__name__)
# 经 APIRouter 取得 router，供 service_tier_policy_api 后续步骤使用
router = APIRouter()


# 定义异步函数 _enterprise，接收 db, actor, requested, lock
async def _enterprise(db, actor, requested, *, lock=False):
    # 依据 actor.is_admin 区分处理路径，保证 _enterprise 只执行适用分支
    if actor.is_admin():
        # 用 requested 守住此处前置约束，不满足合法路径时立即拒绝继续
        if requested is None:
            # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(400, "enterprise_id_required")
        # 保存 owner 的阶段状态，供 _enterprise 后续判断与输出复用
        owner = requested
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 保存 owner 的阶段状态，供 _enterprise 后续判断与输出复用
        owner = actor.enterprise_id
        # 用 requested、owner 守住此处前置约束，不满足合法路径时立即拒绝继续
        if requested is not None and requested != owner:
            # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(403, "enterprise_scope_forbidden")
    # 经 select(…).where 取得 statement，供 _enterprise 后续步骤使用
    statement = select(Enterprise).where(Enterprise.id == owner)
    # 依据 lock 区分处理路径，保证 _enterprise 只执行适用分支
    if lock:
        # 经 statement.with_for_update(…).execution_options 取得 statement，供 _enterprise 后续步骤使用
        statement = statement.with_for_update().execution_options(populate_existing=True)
    # 异步调用完成后保留 enterprise，供 _enterprise 后续步骤使用
    enterprise = await db.scalar(statement)
    # 用 enterprise 守住此处前置约束，不满足合法路径时立即拒绝继续
    if enterprise is None:
        # 终止 _enterprise 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "enterprise_not_found")
    # 将 enterprise 交还调用方，作为 _enterprise 的处理结果
    return enterprise


# 定义异步函数 _validate_users，接收 db, enterprise_id, rules
async def _validate_users(db, enterprise_id, rules):
    # 按此处筛选与映射规则准备 ids，限定后续处理的数据范围
    ids = {uid for rule in rules for uid in rule.user_ids}
    # 依据 ids 区分处理路径，保证 _validate_users 只执行适用分支
    if ids:
        # Authentication may have opened an older RR view: validate current ownership and
        # keep it stable until this save/dry-run transaction completes.
        found = set(
            (
                await db.scalars(
                    select(User.id)
                    .where(User.enterprise_id == enterprise_id, User.id.in_(ids))
                    .with_for_update(read=True)
                )
            ).all()
        )
        # 用 found、ids 守住此处前置约束，不满足合法路径时立即拒绝继续
        if found != ids:
            # 终止 _validate_users 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(400, "policy_user_scope_invalid")


# 定义函数 _read，接收 config, enterprise_id
def _read(config, enterprise_id):
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 snapshot_from_config、config 交还调用方，作为 _read 的处理结果
        return snapshot_from_config(config)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError:
        # 记录 _read 此路径的可观察结果，供问题定位与运行追踪使用
        logger.exception("service_tier_policy_read_failed: pass fallback", extra={"enterprise_id": enterprise_id})
        # 将 failed_policy_snapshot、config 交还调用方，作为 _read 的处理结果
        return failed_policy_snapshot(config)


# 定义函数 _view，接收 enterprise_id, snapshot
def _view(enterprise_id, snapshot):
    # 将 enterprise_id、snapshot.version、snapshot.read_error、di… 交还调用方，作为 _view 的处理结果
    return {
        "enterprise_id": enterprise_id,
        "version": snapshot.version,
        "rules": [rule.model_dump(mode="json") for rule in snapshot.rules],
        "response_contracts": dict(snapshot.response_contracts),
        "read_error": snapshot.read_error,
        "read_failure_fallback": "pass",
    }


# 定义异步函数 get_service_tier_policy，接收 enterprise_id, db, current_user
@router.get("/service-tier-policy")
async def get_service_tier_policy(
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    # 异步调用完成后保留 enterprise，供 get_service_tier_policy 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id)
    # 将 success、_view、enterprise.id、_read、enterprise.config 交还调用方，作为 get_service_tier_policy 的处理结果
    return success(data=_view(enterprise.id, _read(enterprise.config, enterprise.id)))


# 定义异步函数 put_service_tier_policy，接收 body, enterprise_id, db, current_user
@router.put("/service-tier-policy")
async def put_service_tier_policy(
    body: PolicyWrite,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    # 用 current_user.is_admin 守住此处前置约束，不满足合法路径时立即拒绝继续
    if current_user.is_admin():
        # 终止 put_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(403, "enterprise_business_write_forbidden")
    # 异步调用完成后保留 enterprise，供 put_service_tier_policy 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id, lock=True)
    # 保存 before 的本次读取快照，后续校验以同一份输入为准
    before = _read(enterprise.config, enterprise.id)
    # 依据 before.read_error 区分处理路径，保证 put_service_tier_policy 只执行适用分支
    if before.read_error:
        # Repair malformed rules only when their original revision remains trustworthy.
        # Resetting a corrupt revision to zero could let stale editors overwrite newer policy.
        raw = enterprise.config.get(CONFIG_KEY) if isinstance(enterprise.config, dict) else None
        # 保存 version 的阶段状态，供 put_service_tier_policy 后续判断与输出复用
        version = raw.get("version", 0) if isinstance(raw, dict) else None
        # 根据 int、version、type 识别可提前完成的路径，避免继续执行后续步骤
        if type(version) is not int or version < 0:
            # 将 error 交还调用方，作为 put_service_tier_policy 的处理结果
            return error("service_tier_policy_version_invalid", 409)
    # 根据 body.expected_version、before.version 识别可提前完成的路径，避免继续执行后续步骤
    if body.expected_version != before.version:
        # 将 error 交还调用方，作为 put_service_tier_policy 的处理结果
        return error("service_tier_policy_version_conflict", 409)
    # 等待 _validate_users 完成 put_service_tier_policy 此阶段的边界操作
    await _validate_users(db, enterprise.id, body.rules)
    # 按此处筛选与映射规则准备 account_ids，限定后续处理的数据范围
    account_ids = {int(key) for key in body.response_contracts}
    # 依据 account_ids 区分处理路径，保证 put_service_tier_policy 只执行适用分支
    if account_ids:
        # 经 set 取得 found，供 put_service_tier_policy 后续步骤使用
        found = set(
            (
                await db.scalars(
                    select(ProviderAccount.id)
                    .where(ProviderAccount.enterprise_id == enterprise.id, ProviderAccount.id.in_(account_ids))
                    .with_for_update(read=True)
                )
            ).all()
        )
        # 用 found、account_ids 守住此处前置约束，不满足合法路径时立即拒绝继续
        if found != account_ids:
            # 终止 put_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(400, "policy_account_scope_invalid")
    # 经 PolicySnapshot 取得 after，供 put_service_tier_policy 后续步骤使用
    after = PolicySnapshot(before.version + 1, tuple(body.rules), response_contracts=body.response_contracts)
    # 经 dict 取得 config，供 put_service_tier_policy 后续步骤使用
    config = dict(enterprise.config or {})
    # 为 put_service_tier_policy 固定 config[CONFIG_KEY] 的成员与顺序，后续处理以此集合为边界
    config[CONFIG_KEY] = {
        "version": after.version,
        "rules": [r.model_dump(mode="json") for r in after.rules],
        "response_contracts": dict(after.response_contracts),
    }
    # 保存 enterprise.config 的阶段状态，供 put_service_tier_policy 后续判断与输出复用
    enterprise.config = config
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 AuditService.log 完成 put_service_tier_policy 此阶段的边界操作
        await AuditService.log(
            db,
            user_id=current_user.id,
            enterprise_id=enterprise.id,
            action="service_tier_policy.update",
            target_type="enterprise",
            target_id=enterprise.id,
            detail={
                "before": _view(enterprise.id, before),
                "after": _view(enterprise.id, after),
                **({"repaired_policy": raw} if before.read_error else {}),
            },
            is_privileged=True,
        )
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 回滚事务，撤销尚未提交的数据库变更
        await db.rollback()
        # 终止 put_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 将 success、_view、enterprise.id、after 交还调用方，作为 put_service_tier_policy 的处理结果
    return success(data=_view(enterprise.id, after))


async def _pricing_preview(db, *, enterprise_id, account, provider, binding, tier, collection_code):
    """Read the same published rule and tier prices as admission, without a reservation."""

    # 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
    from app.domains.accounting.model_prices import ModelPriceService

    # 复用共享边界 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
    from app.domains.accounting.pricing_contracts import GovernancePricingError, GovernancePricingMode

    # 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
    from app.domains.accounting.pricing_lock import lock_pricing_configuration

    # 复用共享边界 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
    from app.domains.accounting.pricing_resolver import (
        GovernancePricingRuleResolver,
        PricingRuleResolutionContext,
        SqlAlchemyPricingRuleSource,
    )

    # 复用共享边界 app.domains.api_support，避免在本模块复制其规则
    from app.domains.api_support import ApiBoundaryError

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 异步调用完成后保留 at，供 _pricing_preview 后续步骤使用
        at = await lock_pricing_configuration(db, enterprise_id)
        # 异步调用完成后保留 model_id，供 _pricing_preview 后续步骤使用
        model_id = await db.scalar(
            select(ModelCollectionSource.collection_id)
            .join(ModelCollection, ModelCollection.id == ModelCollectionSource.collection_id)
            .where(
                ModelCollection.code == collection_code,
                ModelCollectionSource.account_model_binding_id == binding.id,
                ModelCollectionSource.enterprise_id == enterprise_id,
                ModelCollectionSource.status == "active",
            )
        )
        # 用 model_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if model_id is None:
            # 终止 _pricing_preview 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("policy_model_mapping_missing_or_ambiguous")
        # 异步调用完成后保留 rule，供 _pricing_preview 后续步骤使用
        rule = await GovernancePricingRuleResolver(SqlAlchemyPricingRuleSource(db)).resolve(
            PricingRuleResolutionContext(enterprise_id, provider.id, account.id, at)
        )
        # 用 rule.pricing_mode.value、account.governance_mode 守住此处前置约束，不满足合法路径时立即拒绝继续
        if rule.pricing_mode.value != account.governance_mode:
            # 终止 _pricing_preview 此条失败路径，将异常交给调用方决定后续处理
            raise GovernancePricingError("gateway_governance_mode_mismatch")
        # 根据 rule.pricing_mode、GovernancePricingMode.EXEMPT 识别可提前完成的路径，避免继续执行后续步骤
        if rule.pricing_mode is GovernancePricingMode.EXEMPT:
            # 将 此分支约定的值 交还调用方，作为 _pricing_preview 的处理结果
            return {"status": "resolved", "source": "exempt", "rates": []}
        # 异步调用完成后保留 rule，供 _pricing_preview 后续步骤使用
        rule = await ModelPriceService(db).bind(rule, model_id, tier, at)
        # 将 rule.native_unit_code、rule.id、rule.version_no、rule.ca… 交还调用方，作为 _pricing_preview 的处理结果
        return {
            "status": "resolved",
            "source": rule.catalog_snapshot["tier_price_source"],
            "tier_multiplier": rule.catalog_snapshot["tier_multiplier"],
            "currency": rule.native_unit_code,
            "rule_id": rule.id,
            "rule_version": rule.version_no,
            "account_or_provider_multiplier": str(rule.upstream_billing_multiplier),
            "conversion_rate": str(rule.native_to_quota_eq_rate),
            "rates": [
                {
                    "dimension": line.usage_dimension,
                    "quantity_unit": line.quantity_unit,
                    "unit_size": str(line.unit_size),
                    "unit_price": str(line.native_unit_rate),
                }
                for line in rule.rate_lines
            ],
        }
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ApiBoundaryError, GovernancePricingError) as exc:
        # 将 exc.code 交还调用方，作为 _pricing_preview 的处理结果
        return {"status": "unavailable", "error": exc.code}


# 定义 PolicyDryRun，集中描述该类型的数据与行为
class PolicyDryRun(BaseModel):
    # 经 ConfigDict 取得 model_config，供 service_tier_policy_api 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 user_id，供 service_tier_policy_api 后续步骤使用
    user_id: StrictInt = Field(gt=0)
    # 经 Field 取得 account_id，供 service_tier_policy_api 后续步骤使用
    account_id: StrictInt = Field(gt=0)
    # 经 Field 取得 model，供 service_tier_policy_api 后续步骤使用
    model: str = Field(min_length=1, max_length=255)
    # This is an OpenAI policy simulator; other protocols retain their own runtime validation.
    protocol: Literal["openai_chat", "openai_responses"] = "openai_chat"
    # 保存 service_tier_present 的阶段状态，供 service_tier_policy_api 后续判断与输出复用
    service_tier_present: StrictBool = False
    # 保存 service_tier 的阶段状态，供 service_tier_policy_api 后续判断与输出复用
    service_tier: Any = None
    # Reject oversized unsaved drafts before doing any tenant/account lookups.
    rules: list[dict[str, Any]] | None = Field(default=None, max_length=200)


# 定义异步函数 dry_run_service_tier_policy，接收 body, enterprise_id, db, current_user
@router.post("/service-tier-policy/dry-run")
async def dry_run_service_tier_policy(
    body: PolicyDryRun,
    enterprise_id: int | None = Query(None, gt=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin_or_enterprise_owner),
):
    # 异步调用完成后保留 enterprise，供 dry_run_service_tier_policy 后续步骤使用
    enterprise = await _enterprise(db, current_user, enterprise_id)
    # A user transferred since authentication must not be simulated under their old tenant.
    user = await db.scalar(
        select(User.id).where(User.id == body.user_id, User.enterprise_id == enterprise.id).with_for_update(read=True)
    )
    # 用 user 守住此处前置约束，不满足合法路径时立即拒绝继续
    if user is None:
        # 终止 dry_run_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400, "policy_user_scope_invalid")
    # 按查询约定提取 pair，让后续逻辑区分空结果和实际记录
    pair = (
        await db.execute(
            select(ProviderAccount, Provider)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .where(
                ProviderAccount.id == body.account_id,
                ProviderAccount.enterprise_id == enterprise.id,
                Provider.enterprise_id == enterprise.id,
                ProviderAccount.manual_status == "enabled",
                Provider.status == "active",
            )
        )
    ).first()
    # 用 pair 守住此处前置约束，不满足合法路径时立即拒绝继续
    if pair is None:
        # 终止 dry_run_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400, "policy_account_scope_invalid")
    # 保存 (account, provider) 的阶段状态，供 dry_run_service_tier_policy 后续判断与输出复用
    account, provider = pair

    # 复用共享边界 app.domains.accounting.gateway_admission，避免在本模块复制其规则
    from app.domains.accounting.gateway_admission import _provider_supports

    # 用 _provider_supports、provider、body.protocol 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not _provider_supports(provider, body.protocol):
        # 终止 dry_run_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400, "policy_account_protocol_unsupported")
    # 按查询约定提取 bindings，让后续逻辑区分空结果和实际记录
    bindings = (
        await db.scalars(
            select(ProviderAccountModel)
            .join(ProviderModel, ProviderModel.id == ProviderAccountModel.provider_model_id)
            .join(ModelCollectionSource, ModelCollectionSource.account_model_binding_id == ProviderAccountModel.id)
            .join(ModelCollection, ModelCollection.id == ModelCollectionSource.collection_id)
            .where(
                ProviderAccountModel.provider_account_id == account.id,
                ProviderModel.provider_id == provider.id,
                # Use the same usable binding/model conditions as candidate admission.
                ProviderModel.is_active.is_(True),
                ProviderModel.availability_status == "available",
                ProviderAccountModel.is_active.is_(True),
                ProviderAccountModel.is_manually_disabled.is_(False),
                ProviderAccountModel.discovery_status == "available",
                func.length(func.trim(ProviderAccountModel.remote_model_id)) > 0,
                ModelCollection.status == "active",
                ModelCollection.enterprise_id == enterprise.id,
                ModelCollectionSource.status == "active",
                ModelCollection.code == body.model,
            )
        )
    ).all()
    # 用 len、bindings 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(bindings) != 1:
        # 终止 dry_run_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400, "policy_model_mapping_missing_or_ambiguous")
    # 经 upstream_model_name 取得 outbound_model，供 dry_run_service_tier_policy 后续步骤使用
    outbound_model = upstream_model_name(bindings[0])
    # 保存 snapshot 的本次读取快照，后续校验以同一份输入为准
    snapshot = _read(enterprise.config, enterprise.id)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 body.rules 区分处理路径，保证 dry_run_service_tier_policy 只执行适用分支
        if body.rules is not None:
            # 恢复 parsed 的结构化输入，后续逻辑只处理解析后的数据形状
            parsed = PolicyWrite.model_validate({"expected_version": snapshot.version, "rules": body.rules})
            # 等待 _validate_users 完成 dry_run_service_tier_policy 此阶段的边界操作
            await _validate_users(db, enterprise.id, parsed.rules)
            # 经 PolicySnapshot 取得 snapshot，供 dry_run_service_tier_policy 后续步骤使用
            snapshot = PolicySnapshot(
                snapshot.version, tuple(parsed.rules), response_contracts=snapshot.response_contracts
            )
        # 经 parse_client_tier 取得 client，供 dry_run_service_tier_policy 后续步骤使用
        client = parse_client_tier({"service_tier": body.service_tier} if body.service_tier_present else {})
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError as exc:
        # 终止 dry_run_service_tier_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400, str(exc)) from exc
    # 经 evaluate_policy 取得 decision，供 dry_run_service_tier_policy 后续步骤使用
    decision = evaluate_policy(
        snapshot,
        client,
        user_id=user,
        account_type="apikey" if account.auth_scheme == "api_key" else "unknown",
        outbound_model=outbound_model,
        is_openai=body.protocol.startswith("openai_"),
    )
    # 经 decision.as_dict 取得 data，供 dry_run_service_tier_policy 后续步骤使用
    data = decision.as_dict()
    # 保存 pricing_tier 的阶段状态，供 dry_run_service_tier_policy 后续判断与输出复用
    pricing_tier = decision.outgoing_tier
    # 依据 pricing_tier 区分处理路径，保证 dry_run_service_tier_policy 只执行适用分支
    if pricing_tier in {None, "auto", "scale"}:
        # 保存 pricing_tier 的阶段状态，供 dry_run_service_tier_policy 后续判断与输出复用
        pricing_tier = "default"
    # 通过 data.update 维护 dry_run_service_tier_policy 的阶段集合，使后续成员处理基于最新状态
    data.update(
        {
            "outbound_model": outbound_model,
            "client_present": client.present,
            "client_raw": client.raw,
            "expected_pricing": "blocked" if decision.action == "block" else pricing_tier,
        }
    )
    # 保存 data['pricing'] 的阶段状态，供 dry_run_service_tier_policy 后续判断与输出复用
    data["pricing"] = (
        {"status": "blocked", "source": "blocked", "rates": []}
        if decision.action == "block"
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else await _pricing_preview(
            db,
            enterprise_id=enterprise.id,
            account=account,
            provider=provider,
            binding=bindings[0],
            tier=pricing_tier,
            collection_code=body.model,
        )
    )
    # 将 success、data 交还调用方，作为 dry_run_service_tier_policy 的处理结果
    return success(data=data)
