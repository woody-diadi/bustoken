"""Confirm and publish selected original prices and a PAYG rule in one transaction."""

# Schemas reject ambiguous selections; the coordinator owns one lock and no commits.
from __future__ import annotations

# 装配 datetime 依赖，使 pricing_publication 使用标准接口完成其职责
from datetime import datetime

# 装配 Any, Self 依赖，使 pricing_publication 使用标准接口完成其职责
from typing import Any, Self

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, model_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest

# 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import ModelPriceService, price_payload

# 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用共享边界 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion

# 复用共享边界 app.domains.accounting.pricing_schemas，避免在本模块复制其规则
from app.domains.accounting.pricing_schemas import PricingRuleRead

# 复用共享边界 app.domains.accounting.pricing_service，避免在本模块复制其规则
from app.domains.accounting.pricing_service import GovernancePricingAdminService

# 复用共享边界 app.domains.accounting.rate_schemas，避免在本模块复制其规则
from app.domains.accounting.rate_schemas import RateCatalogRead

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, public_model

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount


class PublicationSelection(BaseModel):
    """A selected catalog and/or rule, bound to explicit enterprise UI context."""

    # Catalog-only tasks do not require an unrelated supplier selection.
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 provider_id，供 pricing_publication 后续步骤使用
    provider_id: int | None = Field(default=None, gt=0)
    # 经 Field 取得 provider_account_id，供 pricing_publication 后续步骤使用
    provider_account_id: int | None = Field(default=None, gt=0)
    # 经 Field 取得 catalog_id，供 pricing_publication 后续步骤使用
    catalog_id: int | None = Field(default=None, gt=0)
    # 经 Field 取得 rule_id，供 pricing_publication 后续步骤使用
    rule_id: int | None = Field(default=None, gt=0)

    # 定义函数 selected_scope，接收 self
    @model_validator(mode="after")
    def selected_scope(self) -> Self:
        # An empty action or an account/rule without a supplier cannot be confirmed.
        if self.catalog_id is None and self.rule_id is None:
            # 终止 selected_scope 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("select a catalog or rule")
        # 用 self.provider_id、self.rule_id、self.provider_account_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (self.rule_id is not None or self.provider_account_id is not None) and self.provider_id is None:
            # 终止 selected_scope 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("provider is required for account or rule")
        # 将 self 交还调用方，作为 selected_scope 的处理结果
        return self


class PublicationApply(PublicationSelection):
    """Apply exactly the content and published baseline shown by preview."""

    # This digest is a freshness guard, never an authorization credential.
    preview_key: str = Field(pattern=r"^[0-9a-f]{64}$")


class PublicationResult(BaseModel):
    """The selected versions share one cutover; omitted resources are unchanged."""

    # Existing public version shapes remain consistent with list/detail endpoints.
    catalog: RateCatalogRead | None
    # 固定 rule 的字段类型边界，供构造与后续校验保持一致
    rule: PricingRuleRead | None
    # 固定 published_at 的字段类型边界，供构造与后续校验保持一致
    published_at: datetime


class PublicationPreview(BaseModel):
    """Selected drafts and current published versions for a single confirmation."""

    # Both baseline and draft content participate in the server-computed fingerprint.
    preview_key: str
    # 固定 catalog 的字段类型边界，供构造与后续校验保持一致
    catalog: RateCatalogRead | None
    # 固定 rule 的字段类型边界，供构造与后续校验保持一致
    rule: PricingRuleRead | None
    # 固定 current_catalog 的字段类型边界，供构造与后续校验保持一致
    current_catalog: RateCatalogRead | None
    # 固定 current_rule 的字段类型边界，供构造与后续校验保持一致
    current_rule: PricingRuleRead | None


# 定义函数 _public，接收 row
def _public(row: Any) -> dict[str, Any] | None:
    # Keep internal account keys out of both preview and publication responses.
    return (
        None
        if row is None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else public_model(
            row,
            hidden={"provider_account_key", "subscription_product_version_key"},
        )
    )


class PricingPublicationService:
    """Compose existing publication commands without introducing durable orchestration."""

    # 定义函数 __init__，接收 self, session
    def __init__(self, session: AsyncSession) -> None:
        # All reads, validation and writes must use the caller's single transaction.
        self.session = session
        # 经 ModelPriceService 取得 self.prices，供 __init__ 后续步骤使用
        self.prices = ModelPriceService(session)
        # 经 GovernancePricingAdminService 取得 self.rules，供 __init__ 后续步骤使用
        self.rules = GovernancePricingAdminService(session)

    # 定义异步函数 _state，接收 self, owner, actor, selection
    async def _state(self, owner: int, actor: int, selection: PublicationSelection) -> tuple[dict[str, Any], Any, Any]:
        # Validate caller context before reading selected rule contents, including catalog-only entry.
        if selection.provider_id is not None:
            # 异步调用完成后保留 provider，供 _state 后续步骤使用
            provider = await self.session.get(Provider, selection.provider_id, populate_existing=True)
            # 用 provider、provider.enterprise_id、owner 守住此处前置约束，不满足合法路径时立即拒绝继续
            if provider is None or provider.enterprise_id not in {None, owner}:
                # 终止 _state 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("pricing_publication_scope_mismatch", status_code=409)
        # 依据 selection.provider_account_id 区分处理路径，保证 _state 只执行适用分支
        if selection.provider_account_id is not None:
            # 异步调用完成后保留 account，供 _state 后续步骤使用
            account = await self.session.get(ProviderAccount, selection.provider_account_id, populate_existing=True)
            # 用 account、account.enterprise_id、owner、account.provider_id、selectio… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if account is None or account.enterprise_id != owner or account.provider_id != selection.provider_id:
                # 终止 _state 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("pricing_publication_scope_mismatch", status_code=409)
        # All aggregate rows are current locking reads; an earlier authentication RR view is irrelevant.
        catalog = await self.prices.catalog(owner, selection.catalog_id) if selection.catalog_id else None
        # 保存 rule 的阶段状态，供 _state 后续判断与输出复用
        rule = None
        # 依据 selection.rule_id 区分处理路径，保证 _state 只执行适用分支
        if selection.rule_id is not None:
            # 异步调用完成后保留 rule，供 _state 后续步骤使用
            rule = await self.session.scalar(
                select(QuotaEqPricingRuleVersion)
                .where(
                    QuotaEqPricingRuleVersion.id == selection.rule_id,
                    QuotaEqPricingRuleVersion.enterprise_id == owner,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            # 用 rule 守住此处前置约束，不满足合法路径时立即拒绝继续
            if rule is None:
                # 终止 _state 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("pricing_rule_not_found", status_code=404)
            # 用 rule.provider_id、selection.provider_id、rule.provider_account_id、… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if (
                rule.provider_id != selection.provider_id
                or rule.provider_account_id != selection.provider_account_id
                or rule.scope_type != ("account_contract" if selection.provider_account_id else "provider_default")
                or rule.pricing_mode != "payg"
            ):
                # 终止 _state 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("pricing_publication_scope_mismatch", status_code=409)
        # A retired/published selection cannot silently become a no-op publication.
        if any(row is not None and row.status != "draft" for row in (catalog, rule)):
            # 终止 _state 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("pricing_publication_stale", status_code=409)
        # 异步调用完成后保留 current_catalog，供 _state 后续步骤使用
        current_catalog = await self.prices.current(owner)
        # 保存 current_rule 的阶段状态，供 _state 后续判断与输出复用
        current_rule = None
        # 依据 selection.provider_id 区分处理路径，保证 _state 只执行适用分支
        if selection.provider_id is not None:
            # 按查询约定提取 current_rules，让后续逻辑区分空结果和实际记录
            current_rules = (
                (
                    await self.session.execute(
                        select(QuotaEqPricingRuleVersion)
                        .where(
                            QuotaEqPricingRuleVersion.enterprise_id == owner,
                            QuotaEqPricingRuleVersion.provider_id == selection.provider_id,
                            QuotaEqPricingRuleVersion.provider_account_id.is_(None)
                            if selection.provider_account_id is None
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else QuotaEqPricingRuleVersion.provider_account_id == selection.provider_account_id,
                            QuotaEqPricingRuleVersion.scope_type
                            == ("account_contract" if selection.provider_account_id else "provider_default"),
                            QuotaEqPricingRuleVersion.pricing_mode == "payg",
                            QuotaEqPricingRuleVersion.status == "published",
                        )
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                )
                .scalars()
                .all()
            )
            # 用 len、current_rules 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(current_rules) > 1:
                # 终止 _state 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("pricing_rule_ambiguous", status_code=409)
            # 保存 current_rule 的阶段状态，供 _state 后续判断与输出复用
            current_rule = current_rules[0] if current_rules else None
        # Account contracts inherit provider calendars/tier overrides; a provider publication invalidates confirmation too.
        inherited_rule = None
        # 依据 selection.provider_account_id 区分处理路径，保证 _state 只执行适用分支
        if selection.provider_account_id is not None:
            # 按查询约定提取 inherited，让后续逻辑区分空结果和实际记录
            inherited = (
                (
                    await self.session.execute(
                        select(QuotaEqPricingRuleVersion)
                        .where(
                            QuotaEqPricingRuleVersion.enterprise_id == owner,
                            QuotaEqPricingRuleVersion.provider_id == selection.provider_id,
                            QuotaEqPricingRuleVersion.provider_account_id.is_(None),
                            QuotaEqPricingRuleVersion.scope_type == "provider_default",
                            QuotaEqPricingRuleVersion.pricing_mode == "payg",
                            QuotaEqPricingRuleVersion.status == "published",
                        )
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                )
                .scalars()
                .all()
            )
            # 用 len、inherited 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(inherited) > 1:
                # 终止 _state 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("pricing_rule_ambiguous", status_code=409)
            # 保存 inherited_rule 的阶段状态，供 _state 后续判断与输出复用
            inherited_rule = _public(inherited[0]) if inherited else None
        # Include price rows, not only version_no: an editor may change an existing draft in place.
        prices = [price_payload(row) for row in await self.prices.rates(catalog.id)] if catalog else []
        # 为 _state 固定 state 的成员与顺序，后续处理以此集合为边界
        state = {
            "catalog": _public(catalog),
            "rule": _public(rule),
            "current_catalog": _public(current_catalog),
            "current_rule": _public(current_rule),
        }
        # 恢复 selection_values 的结构化输入，后续逻辑只处理解析后的数据形状
        selection_values = PublicationSelection.model_validate(
            selection.model_dump(include=set(PublicationSelection.model_fields))
        )
        # 经 canonical_digest 取得 key，供 _state 后续步骤使用
        key = canonical_digest(
            {
                "enterprise_id": owner,
                "actor": actor,
                "selection": selection_values.model_dump(),
                "state": state,
                "prices": prices,
                "inherited_provider_rule": inherited_rule,
            }
        )
        # 将 catalog、rule、key、state 交还调用方，作为 _state 的处理结果
        return {"preview_key": key, **state}, catalog, rule

    # 定义异步函数 preview，接收 self, owner, actor, selection
    async def preview(self, owner: int, actor: int, selection: PublicationSelection) -> dict[str, Any]:
        # A short tenant gate prevents a confirmation from mixing two concurrent editor versions.
        await lock_pricing_configuration(self.session, owner, intent="draft")
        # 异步调用完成后保留 (state, _, _)，供 preview 后续步骤使用
        state, _, _ = await self._state(owner, actor, selection)
        # 将 state 交还调用方，作为 preview 的处理结果
        return state

    # 定义异步函数 publish，接收 self, owner, actor, selection
    async def publish(self, owner: int, actor: int, selection: PublicationApply) -> dict[str, Any]:
        # Lock once before all state reads; every selected version uses this exact cutover instant.
        at = await lock_pricing_configuration(self.session, owner, intent="publish")
        # 异步调用完成后保留 (state, catalog, rule)，供 publish 后续步骤使用
        state, catalog, rule = await self._state(owner, actor, selection)
        # 用 selection.preview_key、state 守住此处前置约束，不满足合法路径时立即拒绝继续
        if state["preview_key"] != selection.preview_key:
            # 终止 publish 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("pricing_publication_stale", status_code=409)
        # Existing commands validate and retire old versions inside this same transaction.
        if catalog is not None:
            # 异步调用完成后保留 catalog，供 publish 后续步骤使用
            catalog = await self.prices.publish(owner, catalog.id, actor, locked_at=at)
        # 依据 rule 区分处理路径，保证 publish 只执行适用分支
        if rule is not None:
            # 异步调用完成后保留 rule，供 publish 后续步骤使用
            rule = await self.rules.publish(rule, publisher_user_id=actor, published_at=at, locked_at=at)
        # Build the receipt before committing so refresh/serialization cannot misreport a committed success.
        await self.session.flush()
        # 将 _public、catalog、rule、at.isoformat 交还调用方，作为 publish 的处理结果
        return {"catalog": _public(catalog), "rule": _public(rule), "published_at": at.isoformat()}
