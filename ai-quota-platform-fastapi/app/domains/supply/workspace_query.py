"""Tenant-scoped projections for configuration editing and conflict detection."""

# 模块说明：实现 workspace_query 的职责、边界和可观察行为。

# 装配 Any 依赖，使 workspace_query 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest

# 复用共享边界 app.domains.accounting.pricing_models，避免在本模块复制其规则
from app.domains.accounting.pricing_models import (
    QuotaEqPricingRuleVersion,
)

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import CollectionAlias, ModelCollection, ModelCollectionSource

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, public_model, utc_now

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, AccountPoolMembership, Provider, ProviderAccount, RoutingPolicy

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import ProviderSubscriptionProduct, ProviderSubscriptionProductVersion

# 复用共享边界 app.domains.supply.workspace_pricing，避免在本模块复制其规则
from app.domains.supply.workspace_pricing import parsed_time


# 业务意图：Read public configuration, using the provider as the mutation lock.
async def workspace_state(
    db: AsyncSession,
    provider_id: int,
    enterprise_id: int,
    *,
    lock: bool = False,
) -> dict[str, Any]:
    """Read public configuration, using the provider as the mutation lock."""
    # 调用 where 获取 query，供后续业务分支继续处理。
    query = select(Provider).where(
        Provider.id == provider_id,
        Provider.enterprise_id == enterprise_id,
        Provider.scope_key == f"enterprise:{enterprise_id}",
    )
    # 调用 scalar 获取 provider，供后续业务分支继续处理。
    provider = await db.scalar(query.with_for_update() if lock else query)
    # 根据 provider is None 选择对应业务分支。
    if provider is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ApiBoundaryError("workspace_not_found", status_code=404)

    # 业务意图：Bound aggregate sizes and order rows for deterministic previews.
    async def rows(model: Any, *conditions: Any) -> list[dict[str, Any]]:
        """Bound aggregate sizes and order rows for deterministic previews."""
        # 调用 limit 获取 statement，供后续业务分支继续处理。
        statement = select(model).where(*conditions).order_by(model.id).limit(5001)
        # 根据 lock 选择对应业务分支。
        if lock:
            # 调用 with_for_update 获取 statement，供后续业务分支继续处理。
            statement = statement.with_for_update()
        # 调用 list 获取 result，供后续业务分支继续处理。
        result = list((await db.scalars(statement)).all())
        # 根据 len(result) > 5000 选择对应业务分支。
        if len(result) > 5000:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ApiBoundaryError("workspace_size_limit", status_code=409)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [public_model(item) for item in result]

    # 调用 rows 获取 accounts，供后续业务分支继续处理。
    accounts = await rows(
        ProviderAccount, ProviderAccount.provider_id == provider_id, ProviderAccount.enterprise_id == enterprise_id
    )
    # 准备 fields，作为当前流程的中间状态或输出数据。
    fields = (
        "id",
        "account_label",
        "provider_id",
        "enterprise_id",
        "manual_status",
        "governance_mode",
        "subscription_product_id",
        "version",
        "base_url",
        "scope_key",
    )
    # 准备 accounts，作为当前流程的中间状态或输出数据。
    accounts = [{key: row[key] for key in fields} for row in accounts]
    # 准备 ids，作为当前流程的中间状态或输出数据。
    ids = [row["id"] for row in accounts]
    # 调用 rows 获取 models，供后续业务分支继续处理。
    models = await rows(ProviderModel, ProviderModel.provider_id == provider_id)
    # 调用 rows 获取 rules，供后续业务分支继续处理。
    rules = await rows(
        QuotaEqPricingRuleVersion,
        QuotaEqPricingRuleVersion.provider_id == provider_id,
        QuotaEqPricingRuleVersion.enterprise_id == enterprise_id,
    )
    # 工作区聚合供应商规则与模型绑定；原价由企业目录维护，不再加载规则价格子表。
    state: dict[str, Any] = {
        "provider": public_model(provider),
        "accounts": accounts,
        "models": models,
        "rules": rules,
        "bindings": await rows(ProviderAccountModel, ProviderAccountModel.provider_account_id.in_(ids)),
        "collections": await rows(ModelCollection, ModelCollection.enterprise_id == enterprise_id),
        "collection_sources": await rows(ModelCollectionSource, ModelCollectionSource.enterprise_id == enterprise_id),
        "aliases": await rows(CollectionAlias, CollectionAlias.enterprise_id == enterprise_id),
        "products": await rows(
            ProviderSubscriptionProduct,
            ProviderSubscriptionProduct.provider_id == provider_id,
            ProviderSubscriptionProduct.enterprise_id == enterprise_id,
        ),
        "product_versions": await rows(
            ProviderSubscriptionProductVersion,
            ProviderSubscriptionProductVersion.provider_id == provider_id,
            ProviderSubscriptionProductVersion.enterprise_id == enterprise_id,
        ),
        "pools": await rows(
            AccountPool, AccountPool.provider_id == provider_id, AccountPool.enterprise_id == enterprise_id
        ),
        "memberships": await rows(AccountPoolMembership, AccountPoolMembership.account_id.in_(ids)),
        "routing": await rows(RoutingPolicy, RoutingPolicy.enterprise_id == enterprise_id),
    }
    # 调用 utc_now 获取 now，供后续业务分支继续处理。
    now = utc_now()
    # 准备 state['effective_ids']，作为当前流程的中间状态或输出数据。
    state["effective_ids"] = {
        key: [
            row["id"]
            for row in state[key]
            if row["status"] == "published"
            and parsed_time(row["effective_from"]) <= now
            and (row["effective_to"] is None or parsed_time(row["effective_to"]) > now)
        ]
        for key in ("rules",)
    }
    # 调用 canonical_digest 获取 state['state_digest']，供后续业务分支继续处理。
    state["state_digest"] = canonical_digest(state)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return state
