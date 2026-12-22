"""Atomic enterprise collection editing, explicit source membership and price activation."""

# 装配 UTC, datetime 依赖，使 collections 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Literal 依赖，使 collections 使用标准接口完成其职责
from typing import Literal

# 装配 uuid4 依赖，使 collections 使用标准接口完成其职责
from uuid import uuid4

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import ALIAS_NORMALIZATION_VERSION, canonical_digest

# 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
from app.domains.accounting.model_prices import (
    ModelPriceInput,
    ModelPriceService,
    PriceDocument,
    PriceImport,
    PriceImportTarget,
    PriceInput,
    price_payload,
)

# 复用共享边界 app.domains.accounting.payg_schedule，避免在本模块复制其规则
from app.domains.accounting.payg_schedule import Dimension

# 复用共享边界 app.domains.accounting.pricing_lock，避免在本模块复制其规则
from app.domains.accounting.pricing_lock import lock_pricing_configuration

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import (
    CollectionAlias,
    CollectionOperation,
    ModelCollection,
    ModelCollectionSource,
    QuotaEqModelRate,
)

# 复用共享边界 app.domains.accounting.rate_resolver，避免在本模块复制其规则
from app.domains.accounting.rate_resolver import normalize_model_alias

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, public_model


# 定义 CollectionSourceRule，集中描述该类型的数据与行为
class CollectionSourceRule(BaseModel):
    # 经 ConfigDict 取得 model_config，供 collections 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 provider_id，供 collections 后续步骤使用
    provider_id: int = Field(gt=0, strict=True)
    # 经 Field 取得 pool_id，供 collections 后续步骤使用
    pool_id: int = Field(gt=0, strict=True)
    # 经 Field 取得 remote_model_id，供 collections 后续步骤使用
    remote_model_id: str = Field(min_length=1, max_length=255)
    # 经 Field 取得 endpoint_identities，供 collections 后续步骤使用
    endpoint_identities: list[str] | None = Field(default=None, max_length=2000)


# 定义 CollectionSourcePreview，集中描述该类型的数据与行为
class CollectionSourcePreview(BaseModel):
    # 经 ConfigDict 取得 model_config，供 collections 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 enterprise_id，供 collections 后续步骤使用
    enterprise_id: int | None = Field(default=None, gt=0, strict=True)
    # 经 Field 取得 source_rules，供 collections 后续步骤使用
    source_rules: list[CollectionSourceRule] = Field(min_length=1, max_length=100)


# 定义 CollectionWrite，集中描述该类型的数据与行为
class CollectionWrite(BaseModel):
    # 经 ConfigDict 取得 model_config，供 collections 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 idempotency_key，供 collections 后续步骤使用
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    # 经 Field 取得 enterprise_id，供 collections 后续步骤使用
    enterprise_id: int | None = Field(default=None, gt=0)
    # 经 Field 取得 expected_version，供 collections 后续步骤使用
    expected_version: int | None = Field(default=None, gt=0)
    # 经 Field 取得 display_name，供 collections 后续步骤使用
    display_name: str | None = Field(default=None, min_length=1, max_length=128)
    # 经 Field 取得 model_family，供 collections 后续步骤使用
    model_family: str | None = Field(default=None, min_length=1, max_length=64)
    # 经 Field 取得 aliases，供 collections 后续步骤使用
    aliases: list[str] | None = Field(default=None, max_length=100)
    # 经 Field 取得 source_preview_digest，供 collections 后续步骤使用
    source_preview_digest: str | None = Field(default=None, min_length=64, max_length=64)
    # 经 Field 取得 source_rules，供 collections 后续步骤使用
    source_rules: list[CollectionSourceRule] | None = Field(default=None, max_length=100)
    # 经 Field 取得 source_binding_ids，供 collections 后续步骤使用
    source_binding_ids: list[int] | None = Field(default=None, max_length=2000)
    # 保存 prices 的阶段状态，供 collections 后续判断与输出复用
    prices: dict[Dimension, PriceInput | None] | None = None
    # 保存 currency 的阶段状态，供 collections 后续判断与输出复用
    currency: Literal["CNY", "USD"] = "CNY"
    # 保存 enable 的阶段状态，供 collections 后续判断与输出复用
    enable: bool | None = None
    # 经 Field 取得 route_targets，供 collections 后续步骤使用
    route_targets: list[dict] | None = Field(default=None, max_length=100)


# 定义 CollectionService，集中描述该类型的数据与行为
class CollectionService:
    # 定义函数 __init__，接收 self, session
    def __init__(self, session: AsyncSession):
        # 保存 self.session 的阶段状态，供 __init__ 后续判断与输出复用
        self.session = session
        # 保存 self.result 的阶段状态，供 __init__ 后续判断与输出复用
        self.result: dict | None = None

    async def preview_sources(self, owner: int, rules: list[CollectionSourceRule]):
        """Expand an explicit scope once; saved collections never grow merely through pool membership."""

        # 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
        from app.domains.supply.model_identity import binding_endpoint_identity

        # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
        from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount

        # 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
        from app.domains.supply.provider_catalog import ProviderAccountModel

        # 为 preview_sources 固定 sources 的成员与顺序，后续处理以此集合为边界
        sources = {}
        # 逐轮处理 rules，使 preview_sources 按声明的范围推进
        for rule in rules:
            # 异步调用完成后保留 pool，供 preview_sources 后续步骤使用
            pool = await self.session.scalar(
                select(AccountPool)
                .where(
                    AccountPool.enterprise_id == owner,
                    AccountPool.id == rule.pool_id,
                    AccountPool.provider_id == rule.provider_id,
                )
                .with_for_update(read=True)
            )
            # 用 pool 守住此处前置约束，不满足合法路径时立即拒绝继续
            if pool is None:
                # 终止 preview_sources 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_source_pool_scope_invalid", status_code=404)
            # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
            rows = (
                await self.session.execute(
                    select(ProviderAccountModel, ProviderAccount, Provider)
                    .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
                    .join(Provider, Provider.id == ProviderAccount.provider_id)
                    .join(AccountPoolMembership, AccountPoolMembership.account_id == ProviderAccount.id)
                    .where(
                        ProviderAccountModel.enterprise_id == owner,
                        ProviderAccount.enterprise_id == owner,
                        Provider.enterprise_id == owner,
                        Provider.id == rule.provider_id,
                        AccountPoolMembership.enterprise_id == owner,
                        AccountPoolMembership.pool_id == rule.pool_id,
                        AccountPoolMembership.enabled.is_(True),
                        ProviderAccountModel.remote_model_id == rule.remote_model_id,
                        ProviderAccountModel.is_active.is_(True),
                        ProviderAccountModel.is_manually_disabled.is_(False),
                        ProviderAccountModel.discovery_status == "available",
                    )
                    .with_for_update(read=True)
                )
            ).all()
            # 逐轮处理 rows，使 preview_sources 按声明的范围推进
            for binding, account, provider in rows:
                # 依据 binding.remote_model_id、rule.remote_model_id 区分处理路径，保证 preview_sources 只执行适用分支
                if binding.remote_model_id != rule.remote_model_id:
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 依据 rule.endpoint_identities、binding.endpoint_identity 区分处理路径，保证 preview_sources 只执行适用分支
                if rule.endpoint_identities is not None and binding.endpoint_identity not in rule.endpoint_identities:
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 依据 binding.endpoint_identity、binding_endpoint_identity、account、prov… 区分处理路径，保证 preview_sources 只执行适用分支
                if binding.endpoint_identity != binding_endpoint_identity(account, provider):
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
                # 为 preview_sources 固定 sources[binding.id] 的成员与顺序，后续处理以此集合为边界
                sources[binding.id] = {
                    "account_model_binding_id": binding.id,
                    "account_id": account.id,
                    "provider_id": provider.id,
                    "pool_id": pool.id,
                    "remote_model_id": binding.remote_model_id,
                    "endpoint_identity": binding.endpoint_identity,
                }
        # 为 preview_sources 固定 result 的成员与顺序，后续处理以此集合为边界
        result = {"source_binding_ids": sorted(sources), "sources": [sources[key] for key in sorted(sources)]}
        # 将 result、canonical_digest、owner 交还调用方，作为 preview_sources 的处理结果
        return {**result, "source_preview_digest": canonical_digest({"enterprise_id": owner, **result})}

    # 定义异步函数 get，接收 self, owner, collection_id, lock
    async def get(self, owner: int, collection_id: int, *, lock=False):
        # 经 select(…).where 取得 statement，供 get 后续步骤使用
        statement = select(ModelCollection).where(
            ModelCollection.enterprise_id == owner, ModelCollection.id == collection_id
        )
        # 依据 lock 区分处理路径，保证 get 只执行适用分支
        if lock:
            # 经 statement.with_for_update(…).execution_options 取得 statement，供 get 后续步骤使用
            statement = statement.with_for_update().execution_options(populate_existing=True)
        # 异步调用完成后保留 row，供 get 后续步骤使用
        row = await self.session.scalar(statement)
        # 用 row 守住此处前置约束，不满足合法路径时立即拒绝继续
        if row is None:
            # 终止 get 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("collection_not_found", status_code=404)
        # 将 row 交还调用方，作为 get 的处理结果
        return row

    # 定义异步函数 detail，接收 self, row
    async def detail(self, row):
        # 按查询约定提取 aliases，让后续逻辑区分空结果和实际记录
        aliases = (
            await self.session.scalars(
                select(CollectionAlias)
                .where(
                    CollectionAlias.status == "active",
                    CollectionAlias.enterprise_id == row.enterprise_id,
                    CollectionAlias.collection_id == row.id,
                )
                .order_by(CollectionAlias.id)
            )
        ).all()
        # 按查询约定提取 sources，让后续逻辑区分空结果和实际记录
        sources = (
            await self.session.scalars(
                select(ModelCollectionSource).where(
                    ModelCollectionSource.enterprise_id == row.enterprise_id,
                    ModelCollectionSource.collection_id == row.id,
                )
            )
        ).all()
        # 经 ModelPriceService 取得 prices，供 detail 后续步骤使用
        prices = ModelPriceService(self.session)
        # 保存 catalog 的阶段状态，供 detail 后续判断与输出复用
        catalog = (
            await prices.catalog(row.enterprise_id, row.price_catalog_id, read_only=True)
            if row.price_catalog_id
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 依据 row.status、catalog、catalog.status 区分处理路径，保证 detail 只执行适用分支
        if row.status == "active" or catalog is None or catalog.status != "draft":
            # 异步调用完成后保留 catalog，供 detail 后续步骤使用
            catalog = await prices.current(row.enterprise_id)
        # 保存 rates 的阶段状态，供 detail 后续判断与输出复用
        rates = (
            [
                rate
                for rate in await prices.rates(catalog.id)
                if rate.collection_id == row.id and rate.service_tier == "default"
            ]
            if catalog
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else []
        )

        # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
        from app.domains.supply.models import RoutingPolicy

        # 异步调用完成后保留 route，供 detail 后续步骤使用
        route = await self.session.scalar(
            select(RoutingPolicy).where(
                RoutingPolicy.enterprise_id == row.enterprise_id,
                RoutingPolicy.collection_id == row.id,
                RoutingPolicy.status == "active",
            )
        )
        # 将 public_model、row、a.alias、route、aliases 交还调用方，作为 detail 的处理结果
        return {
            **public_model(row),
            "aliases": [a.alias for a in aliases],
            "sources": [public_model(s) for s in sources],
            "route_targets": list(route.targets or []) if route else [],
            "price_plan": {
                "catalog_id": catalog.id,
                "status": catalog.status,
                "currency": rates[0].currency,
                "prices": {
                    r.usage_dimension: {"price": str(r.price_amount), "unit_size": str(r.unit_size)} for r in rates
                },
            }
            if rates and catalog is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None,
        }

    # 定义异步函数 save，接收 self, owner, actor_id, body, collection_id
    async def save(self, owner: int, actor_id: int, body: CollectionWrite, collection_id: int | None = None):
        # 等待 lock_pricing_configuration 完成 save 此阶段的边界操作
        await lock_pricing_configuration(self.session, owner, intent="draft")
        # 经 canonical_digest 取得 digest，供 save 后续步骤使用
        digest = canonical_digest(
            {"actor": actor_id, "collection_id": collection_id, "body": body.model_dump(mode="json")}
        )
        # 依据 body.idempotency_key 区分处理路径，保证 save 只执行适用分支
        if body.idempotency_key:
            # 异步调用完成后保留 receipt，供 save 后续步骤使用
            receipt = await self.session.scalar(
                select(CollectionOperation)
                .where(
                    CollectionOperation.enterprise_id == owner,
                    CollectionOperation.idempotency_key == body.idempotency_key,
                )
                .with_for_update()
            )
            # 依据 receipt 区分处理路径，保证 save 只执行适用分支
            if receipt is not None:
                # 用 receipt.request_digest、digest 守住此处前置约束，不满足合法路径时立即拒绝继续
                if receipt.request_digest != digest:
                    # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                    raise ApiBoundaryError("collection_idempotency_conflict", status_code=409)
                # 保存 self.result 的阶段状态，供 save 后续判断与输出复用
                self.result = receipt.result
                # 将 self.get、owner、receipt.collection_id 交还调用方，作为 save 的处理结果
                return await self.get(owner, receipt.collection_id, lock=True)
        # 依据 body.source_rules 区分处理路径，保证 save 只执行适用分支
        if body.source_rules is not None:
            # 异步调用完成后保留 preview，供 save 后续步骤使用
            preview = await self.preview_sources(owner, body.source_rules)
            # 用 body.source_preview_digest、preview 守住此处前置约束，不满足合法路径时立即拒绝继续
            if body.source_preview_digest != preview["source_preview_digest"]:
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_source_preview_stale", status_code=409)
            # 经 body.model_copy 取得 body，供 save 后续步骤使用
            body = body.model_copy(
                update={
                    "source_binding_ids": sorted(
                        set(body.source_binding_ids or []) | set(preview["source_binding_ids"])
                    )
                }
            )
        # 保存 row 的阶段状态，供 save 后续判断与输出复用
        row = await self.get(owner, collection_id, lock=True) if collection_id else None
        # 用 row、body.expected_version、row.version 守住此处前置约束，不满足合法路径时立即拒绝继续
        if row is not None and body.expected_version != row.version:
            # 终止 save 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("collection_version_conflict", status_code=409)
        # 依据 row 区分处理路径，保证 save 只执行适用分支
        if row is None:
            # 用 body.display_name 守住此处前置约束，不满足合法路径时立即拒绝继续
            if body.display_name is None:
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_name_required")
            # 经 ModelCollection 取得 row，供 save 后续步骤使用
            row = ModelCollection(
                enterprise_id=owner,
                code="mc_" + uuid4().hex,
                display_name=body.display_name,
                model_family=body.model_family or "general",
                status="draft",
            )
            # 通过 self.session.add 维护 save 的阶段集合，使后续成员处理基于最新状态
            self.session.add(row)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await self.session.flush()
        # 逐轮处理 此处限定的输入，使 save 按声明的范围推进
        for name in ("display_name", "model_family"):
            # 依据 getattr、body、name 区分处理路径，保证 save 只执行适用分支
            if getattr(body, name) is not None:
                # 调用 setattr 完成 save 此阶段的边界操作
                setattr(row, name, getattr(body, name))
        # 依据 body.aliases 区分处理路径，保证 save 只执行适用分支
        if body.aliases is not None:
            # 按此处筛选与映射规则准备 normalized，限定后续处理的数据范围
            normalized = [normalize_model_alias(a) for a in body.aliases]
            # 用 len、normalized、set 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(normalized) != len(set(normalized)):
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_alias_conflict", status_code=409)
            # 异步调用完成后保留 conflicts，供 save 后续步骤使用
            conflicts = await self.session.scalar(
                select(CollectionAlias.id)
                .where(
                    CollectionAlias.status == "active",
                    CollectionAlias.enterprise_id == owner,
                    CollectionAlias.normalized_alias.in_(normalized),
                    CollectionAlias.collection_id != row.id,
                )
                .limit(1)
                .with_for_update()
            )
            # 用 conflicts 守住此处前置约束，不满足合法路径时立即拒绝继续
            if conflicts:
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_alias_conflict", status_code=409)
            # 按此处筛选与映射规则准备 existing，限定后续处理的数据范围
            existing = {
                a.normalized_alias: a
                for a in (
                    await self.session.scalars(
                        select(CollectionAlias)
                        .where(
                            CollectionAlias.status == "active",
                            CollectionAlias.enterprise_id == owner,
                            CollectionAlias.collection_id == row.id,
                        )
                        .with_for_update()
                    )
                ).all()
            }
            # 逐轮处理 existing.items，使 save 按声明的范围推进
            for key, alias in existing.items():
                # 依据 key、normalized 区分处理路径，保证 save 只执行适用分支
                if key not in normalized:
                    # 保存 alias.status 的阶段状态，供 save 后续判断与输出复用
                    alias.status = "disabled"
            # 逐轮处理 zip、body.aliases、normalized，使 save 按声明的范围推进
            for raw, name in zip(body.aliases, normalized, strict=True):
                # 依据 name、existing 区分处理路径，保证 save 只执行适用分支
                if name in existing:
                    # 经 raw.strip 取得 existing[name].alias，供 save 后续步骤使用
                    existing[name].alias = raw.strip()
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 通过 self.session.add 维护 save 的阶段集合，使后续成员处理基于最新状态
                    self.session.add(
                        CollectionAlias(
                            enterprise_id=owner,
                            collection_id=row.id,
                            alias=raw.strip(),
                            normalized_alias=name,
                            normalization_version=ALIAS_NORMALIZATION_VERSION,
                        )
                    )
        # 依据 body.source_binding_ids 区分处理路径，保证 save 只执行适用分支
        if body.source_binding_ids is not None:

            # 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
            from app.domains.supply.provider_catalog import ProviderAccountModel

            # 经 set 取得 ids，供 save 后续步骤使用
            ids = set(body.source_binding_ids)
            # 按查询约定提取 bindings，让后续逻辑区分空结果和实际记录
            bindings = (
                await self.session.scalars(
                    select(ProviderAccountModel)
                    .where(ProviderAccountModel.enterprise_id == owner, ProviderAccountModel.id.in_(ids))
                    .with_for_update()
                )
            ).all()
            # 用 ids、b.id、bindings 守住此处前置约束，不满足合法路径时立即拒绝继续
            if {b.id for b in bindings} != ids:
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_source_not_found", status_code=404)

            # 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
            from app.domains.supply.model_identity import binding_endpoint_identity

            # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
            from app.domains.supply.models import Provider, ProviderAccount

            # 按查询约定提取 identities，让后续逻辑区分空结果和实际记录
            identities = (
                await self.session.execute(
                    select(ProviderAccountModel, ProviderAccount, Provider)
                    .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
                    .join(Provider, Provider.id == ProviderAccount.provider_id)
                    .where(
                        ProviderAccountModel.id.in_(ids),
                        ProviderAccount.enterprise_id == owner,
                        Provider.enterprise_id == owner,
                    )
                    .with_for_update(read=True)
                )
            ).all()
            # 用 any、len、identities、ids、binding.endpoint_identity 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(identities) != len(ids) or any(
                binding.endpoint_identity != binding_endpoint_identity(account, provider)
                for binding, account, provider in identities
            ):
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_source_identity_changed", status_code=409)
            # 用 any、b.is_manually_disabled、bindings、b.is_active、b.discovery_stat… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if any(not b.is_active or b.is_manually_disabled or b.discovery_status != "available" for b in bindings):
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_source_unconfirmed", status_code=409)
            # 按此处筛选与映射规则准备 current，限定后续处理的数据范围
            current = {
                s.account_model_binding_id: s
                for s in (
                    await self.session.scalars(
                        select(ModelCollectionSource)
                        .where(
                            ModelCollectionSource.collection_id == row.id, ModelCollectionSource.enterprise_id == owner
                        )
                        .with_for_update()
                    )
                ).all()
            }
            # 逐轮处理 current.values，使 save 按声明的范围推进
            for source in current.values():
                # 保存 source.status 的阶段状态，供 save 后续判断与输出复用
                source.status = "active" if source.account_model_binding_id in ids else "disabled"
            # 逐轮处理 bindings，使 save 按声明的范围推进
            for binding in bindings:
                # 依据 binding.id、current 区分处理路径，保证 save 只执行适用分支
                if binding.id in current:
                    # 保存 current[binding.id].endpoint_identity 的阶段状态，供 save 后续判断与输出复用
                    current[binding.id].endpoint_identity = binding.endpoint_identity
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 通过 self.session.add 维护 save 的阶段集合，使后续成员处理基于最新状态
                    self.session.add(
                        ModelCollectionSource(
                            enterprise_id=owner,
                            collection_id=row.id,
                            account_model_binding_id=binding.id,
                            endpoint_identity=binding.endpoint_identity,
                            status="active",
                        )
                    )
        # 经 ModelPriceService 取得 price_service，供 save 后续步骤使用
        price_service = ModelPriceService(self.session)
        # 依据 body.prices 区分处理路径，保证 save 只执行适用分支
        if body.prices is not None:
            # 保存 catalog 的阶段状态，供 save 后续判断与输出复用
            catalog = await price_service.catalog(owner, row.price_catalog_id) if row.price_catalog_id else None
            # 依据 row.status、catalog、catalog.status 区分处理路径，保证 save 只执行适用分支
            if row.status == "active" or catalog is None or catalog.status != "draft":
                # 异步调用完成后保留 catalog，供 save 后续步骤使用
                catalog = await price_service.draft(owner)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 异步调用完成后保留 current_catalog，供 save 后续步骤使用
                current_catalog = await price_service.current(owner)
                # 依据 catalog.base_catalog_id、current_catalog、current_catalog.id 区分处理路径，保证 save 只执行适用分支
                if catalog.base_catalog_id != (current_catalog.id if current_catalog else None):
                    # Rebase only this collection's saved plan. Copying the old whole catalog
                    # would roll back prices published for other collections in the meantime.
                    saved_prices = [
                        price_payload(rate)
                        for rate in await price_service.rates(catalog.id)
                        if rate.collection_id == row.id
                    ]
                    # 异步调用完成后保留 catalog，供 save 后续步骤使用
                    catalog = await price_service.draft(owner)
                    # 等待 self.session.execute 完成 save 此阶段的边界操作
                    await self.session.execute(
                        delete(QuotaEqModelRate).where(
                            QuotaEqModelRate.catalog_id == catalog.id,
                            QuotaEqModelRate.collection_id == row.id,
                        )
                    )
                    # 调用 self.session.add_all 完成 save 此阶段的边界操作
                    self.session.add_all(
                        QuotaEqModelRate(
                            **price, enterprise_id=owner, catalog_id=catalog.id, created_at=catalog.effective_from
                        )
                        for price in saved_prices
                    )
                    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                    await self.session.flush()
            # 等待 price_service.import_prices 完成 save 此阶段的边界操作
            await price_service.import_prices(
                owner,
                PriceImport(
                    catalog_id=catalog.id,
                    preview=False,
                    expected_target=PriceImportTarget.from_catalog(catalog),
                    document=PriceDocument(
                        format_version=1,
                        models=[ModelPriceInput(model=row.code, currency=body.currency, prices=body.prices)],
                    ),
                ),
            )
            # 保存 row.price_catalog_id 的阶段状态，供 save 后续判断与输出复用
            row.price_catalog_id = catalog.id
        # 保存 enabled 的阶段状态，供 save 后续判断与输出复用
        enabled = body.enable if body.enable is not None else row.status == "active"
        # 依据 enabled 区分处理路径，保证 save 只执行适用分支
        if enabled:
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await self.session.flush()
            # 异步调用完成后保留 has_alias，供 save 后续步骤使用
            has_alias = await self.session.scalar(
                select(CollectionAlias.id)
                .where(CollectionAlias.status == "active", CollectionAlias.collection_id == row.id)
                .limit(1)
            )
            # 异步调用完成后保留 has_source，供 save 后续步骤使用
            has_source = await self.session.scalar(
                select(ModelCollectionSource.id)
                .where(ModelCollectionSource.collection_id == row.id, ModelCollectionSource.status == "active")
                .limit(1)
            )
            # 用 has_alias、has_source 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not has_alias or not has_source:
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_alias_and_source_required", status_code=409)

            # 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
            from app.domains.supply.model_identity import binding_endpoint_identity

            # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
            from app.domains.supply.models import Provider, ProviderAccount

            # 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
            from app.domains.supply.provider_catalog import ProviderAccountModel

            # 按查询约定提取 active_sources，让后续逻辑区分空结果和实际记录
            active_sources = (
                await self.session.execute(
                    select(ModelCollectionSource, ProviderAccountModel, ProviderAccount, Provider)
                    .join(
                        ProviderAccountModel, ProviderAccountModel.id == ModelCollectionSource.account_model_binding_id
                    )
                    .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
                    .join(Provider, Provider.id == ProviderAccount.provider_id)
                    .where(ModelCollectionSource.collection_id == row.id, ModelCollectionSource.status == "active")
                    .with_for_update(read=True)
                )
            ).all()
            # 用 any、binding.is_manually_disabled、active_sources、source.enterpris… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if any(
                source.enterprise_id != owner
                or binding.enterprise_id != owner
                or account.enterprise_id != owner
                or provider.enterprise_id != owner
                or not binding.is_active
                or binding.is_manually_disabled
                or binding.discovery_status != "available"
                or not (
                    source.endpoint_identity
                    == binding.endpoint_identity
                    == binding_endpoint_identity(account, provider)
                )
                for source, binding, account, provider in active_sources
            ):
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_source_identity_changed", status_code=409)
            # 保存 catalog 的阶段状态，供 save 后续判断与输出复用
            catalog = (
                await price_service.catalog(owner, row.price_catalog_id)
                if row.price_catalog_id
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else await price_service.current(owner)
            )
            # 依据 row.status、body.prices 区分处理路径，保证 save 只执行适用分支
            if row.status == "active" and body.prices is None:
                # 异步调用完成后保留 catalog，供 save 后续步骤使用
                catalog = await price_service.current(owner)
            # 用 catalog、any、r.collection_id、row.id、price_service.rates 守住此处前置约束，不满足合法路径时立即拒绝继续
            if catalog is None or not any(r.collection_id == row.id for r in await price_service.rates(catalog.id)):
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_price_plan_required", status_code=409)
            # 依据 catalog.status 区分处理路径，保证 save 只执行适用分支
            if catalog.status == "draft":
                # 等待 price_service.publish 完成 save 此阶段的边界操作
                await price_service.publish(owner, catalog.id, actor_id)

            # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
            from app.domains.supply.collection_candidates import save_collection_route

            # 依据 body.route_targets 区分处理路径，保证 save 只执行适用分支
            if body.route_targets is not None:
                # 等待 save_collection_route 完成 save 此阶段的边界操作
                await save_collection_route(self.session, owner, row.id, body.route_targets, actor_id)
            # 用 row.status 守住此处前置约束，不满足合法路径时立即拒绝继续
            elif row.status != "active":
                # 终止 save 此条失败路径，将异常交给调用方决定后续处理
                raise ApiBoundaryError("collection_route_targets_required", status_code=409)

            # Neutral supplier rules are internal defaults, preserving optional explicit advanced rules.
            from app.domains.accounting.pricing_models import QuotaEqPricingRuleVersion

            # 复用共享边界 app.domains.accounting.pricing_service，避免在本模块复制其规则
            from app.domains.accounting.pricing_service import GovernancePricingAdminService

            # 逐轮处理 body.route_targets，使 save 按声明的范围推进
            for target in body.route_targets or []:
                # 保存 provider_id 的阶段状态，供 save 后续判断与输出复用
                provider_id = target["provider_id"]
                # 异步调用完成后保留 existing，供 save 后续步骤使用
                existing = await self.session.scalar(
                    select(QuotaEqPricingRuleVersion.id)
                    .where(
                        QuotaEqPricingRuleVersion.enterprise_id == owner,
                        QuotaEqPricingRuleVersion.provider_id == provider_id,
                        QuotaEqPricingRuleVersion.scope_type == "provider_default",
                        QuotaEqPricingRuleVersion.status == "published",
                    )
                    .limit(1)
                )
                # 依据 existing 区分处理路径，保证 save 只执行适用分支
                if existing is None:
                    # 经 GovernancePricingAdminService 取得 admin，供 save 后续步骤使用
                    admin = GovernancePricingAdminService(self.session)
                    # 异步调用完成后保留 rule，供 save 后续步骤使用
                    rule = await admin.create_draft(
                        enterprise_id=owner,
                        payload={"provider_id": provider_id, "scope_type": "provider_default"},
                        user_id=actor_id,
                    )
                    # 等待 admin.publish 完成 save 此阶段的边界操作
                    await admin.publish(rule, publisher_user_id=actor_id, published_at=datetime.now(UTC))
            # 保存 row.status 的阶段状态，供 save 后续判断与输出复用
            row.status = "active"
        # 依据 body.enable 区分处理路径，保证 save 只执行适用分支
        elif body.enable is False:
            # 保存 row.status 的阶段状态，供 save 后续判断与输出复用
            row.status = "disabled" if collection_id else "draft"
        # 推进 row.version 的累计状态，让后续判定包含本轮处理结果
        row.version += 1

        # 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
        from app.domains.platform.services.audit_service import AuditService

        # 等待 AuditService.log 完成 save 此阶段的边界操作
        await AuditService.log(
            self.session,
            user_id=actor_id,
            enterprise_id=owner,
            is_privileged=True,
            action="model_collection.save",
            target_type="model_collection",
            target_id=row.id,
            detail={
                "version": row.version,
                "status": row.status,
                "request_digest": digest,
                "changed_fields": sorted(body.model_fields_set),
                "price_catalog_id": row.price_catalog_id,
                "source_binding_ids": body.source_binding_ids,
                "aliases": body.aliases,
            },
        )
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await self.session.flush()
        # 依据 body.idempotency_key 区分处理路径，保证 save 只执行适用分支
        if body.idempotency_key:
            # 异步调用完成后保留 self.result，供 save 后续步骤使用
            self.result = await self.detail(row)
            # 通过 self.session.add 维护 save 的阶段集合，使后续成员处理基于最新状态
            self.session.add(
                CollectionOperation(
                    enterprise_id=owner,
                    actor_id=actor_id,
                    collection_id=row.id,
                    idempotency_key=body.idempotency_key,
                    request_digest=digest,
                    result=self.result,
                )
            )
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await self.session.flush()
        # 将 row 交还调用方，作为 save 的处理结果
        return row
