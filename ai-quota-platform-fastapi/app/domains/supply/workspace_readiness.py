"""Configuration readiness uses the same explicit-source resolver as real requests."""

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import CollectionAlias, ModelCollection, ModelCollectionSource

# 复用共享边界 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError, utc_now

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import AccessKey

# 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import explain_collection_exclusions, resolve_collection_candidates

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount, RoutingPolicy

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel


# 定义异步函数 workspace_readiness，接收 db, provider_id, body
async def workspace_readiness(db, provider_id, body):
    # 异步调用完成后保留 account，供 workspace_readiness 后续步骤使用
    account = await db.get(ProviderAccount, body.account_id)
    # 用 account、account.enterprise_id、body.enterprise_id、account.provide… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if account is None or account.enterprise_id != body.enterprise_id or account.provider_id != provider_id:
        # 终止 workspace_readiness 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("workspace_account_scope", status_code=409)
    # 保存 key 的阶段状态，供 workspace_readiness 后续判断与输出复用
    key = await db.get(AccessKey, body.access_key_id) if body.access_key_id else None
    # 用 body.access_key_id、key、key.enterprise_id、body.enterprise_id 守住此处前置约束，不满足合法路径时立即拒绝继续
    if body.access_key_id and (key is None or key.enterprise_id != body.enterprise_id):
        # 终止 workspace_readiness 此条失败路径，将异常交给调用方决定后续处理
        raise ApiBoundaryError("workspace_account_scope", status_code=409)
    # 按查询约定提取 bindings，让后续逻辑区分空结果和实际记录
    bindings = (
        await db.scalars(
            select(ProviderAccountModel).where(
                ProviderAccountModel.enterprise_id == body.enterprise_id,
                ProviderAccountModel.provider_account_id == account.id,
            )
        )
    ).all()
    # 为 workspace_readiness 固定 checks 的成员与顺序，后续处理以此集合为边界
    checks = []
    # 逐轮处理 bindings，使 workspace_readiness 按声明的范围推进
    for binding in bindings:
        # 依据 body.model_names、binding.remote_model_id 区分处理路径，保证 workspace_readiness 只执行适用分支
        if body.model_names and binding.remote_model_id not in body.model_names:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 按查询约定提取 sources，让后续逻辑区分空结果和实际记录
        sources = (
            await db.scalars(
                select(ModelCollectionSource).where(
                    ModelCollectionSource.enterprise_id == body.enterprise_id,
                    ModelCollectionSource.account_model_binding_id == binding.id,
                )
            )
        ).all()
        # 为 workspace_readiness 固定 (reasons, ready_collections) 的成员与顺序，后续处理以此集合为边界
        reasons, ready_collections = [], []
        # 为 workspace_readiness 固定 route_diagnostics 的成员与顺序，后续处理以此集合为边界
        route_diagnostics = []
        # 逐轮处理 sources，使 workspace_readiness 按声明的范围推进
        for source in sources:
            # 异步调用完成后保留 collection，供 workspace_readiness 后续步骤使用
            collection = await db.get(ModelCollection, source.collection_id)
            # 依据 body.requested_model 区分处理路径，保证 workspace_readiness 只执行适用分支
            if body.requested_model:

                # 复用共享边界 app.domains.accounting.rate_resolver，避免在本模块复制其规则
                from app.domains.accounting.rate_resolver import normalize_model_alias

                # 异步调用完成后保留 alias，供 workspace_readiness 后续步骤使用
                alias = await db.scalar(
                    select(CollectionAlias.id).where(
                        CollectionAlias.enterprise_id == body.enterprise_id,
                        CollectionAlias.collection_id == collection.id,
                        CollectionAlias.status == "active",
                        CollectionAlias.normalized_alias == normalize_model_alias(body.requested_model),
                    )
                )
                # 依据 alias 区分处理路径，保证 workspace_readiness 只执行适用分支
                if alias is None:
                    # 跳过本轮剩余步骤，继续处理下一个循环成员
                    continue
            # 按查询约定提取 policies，让后续逻辑区分空结果和实际记录
            policies = (
                await db.scalars(
                    select(RoutingPolicy).where(
                        RoutingPolicy.enterprise_id == body.enterprise_id,
                        RoutingPolicy.collection_id == collection.id,
                        RoutingPolicy.status == "active",
                        RoutingPolicy.enabled.is_(True),
                    )
                )
            ).all()
            # 逐轮处理 policies，使 workspace_readiness 按声明的范围推进
            for policy in policies:
                # 异步调用完成后保留 candidates，供 workspace_readiness 后续步骤使用
                candidates = await resolve_collection_candidates(
                    db, body.enterprise_id, collection.id, policy, body.protocol, "readiness"
                )
                # 异步调用完成后保留 exclusions，供 workspace_readiness 后续步骤使用
                exclusions = await explain_collection_exclusions(
                    db, body.enterprise_id, collection.id, policy, body.protocol
                )
                # 通过 route_diagnostics.append 维护 workspace_readiness 的阶段集合，使后续成员处理基于最新状态
                route_diagnostics.append(
                    {
                        "collection_id": collection.id,
                        "route_id": policy.id,
                        "protocol": body.protocol,
                        "candidates": candidates,
                        "exclusions": exclusions,
                    }
                )
                # 依据 collection.status、collection.price_catalog_id、any、binding.id、row 区分处理路径，保证 workspace_readiness 只执行…
                if (
                    collection.status == "active"
                    and collection.price_catalog_id is not None
                    and any(row["account_model_binding_id"] == binding.id for row in candidates)
                ):
                    # 通过 ready_collections.append 维护 workspace_readiness 的阶段集合，使后续成员处理基于最新状态
                    ready_collections.append(collection.id)
        # 依据 ready_collections 区分处理路径，保证 workspace_readiness 只执行适用分支
        if not ready_collections:
            # 通过 reasons.append 维护 workspace_readiness 的阶段集合，使后续成员处理基于最新状态
            reasons.append("no_explicit_eligible_collection_source")
        # 依据 key、key.status、body.protocol、key.allowed_client_types 区分处理路径，保证 workspace_readiness 只执行适用分支
        if key and (key.status != "active" or body.protocol not in (key.allowed_client_types or [])):
            # 通过 reasons.append 维护 workspace_readiness 的阶段集合，使后续成员处理基于最新状态
            reasons.append("access_key_unavailable")
        # 通过 checks.append 维护 workspace_readiness 的阶段集合，使后续成员处理基于最新状态
        checks.append(
            {
                "model_name": binding.remote_model_id,
                "account_model_binding_id": binding.id,
                "collection_ids": sorted(set(ready_collections)),
                "configuration_ready": not reasons,
                "reasons": reasons,
                "route_diagnostics": route_diagnostics,
            }
        )
    # 将 account.id、checks、utc_now(…).isoformat、utc_now 交还调用方，作为 workspace_readiness 的处理结果
    return {
        "checked_at": utc_now().isoformat(),
        "account_id": account.id,
        "checks": checks,
        "runtime_limits_checked": False,
    }
