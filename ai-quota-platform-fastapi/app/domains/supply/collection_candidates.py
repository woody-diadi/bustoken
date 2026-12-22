"""Explicit enterprise collection sources and deterministic multi-target routing."""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 deepcopy 依赖，使 collection_candidates 使用标准接口完成其职责
from copy import deepcopy

# 装配 UTC, datetime 依赖，使 collection_candidates 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 collection_candidates 使用标准接口完成其职责
import hashlib

# 装配 math 依赖，使 collection_candidates 使用标准接口完成其职责
import math

# 装配 Any 依赖，使 collection_candidates 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Bundle

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection, ModelCollectionSource

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import binding_endpoint_identity

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountLease,
    AccountPool,
    AccountPoolMembership,
    Provider,
    ProviderAccount,
    RoutingPolicy,
)

# 复用共享边界 app.domains.supply.protocols，避免在本模块复制其规则
from app.domains.supply.protocols import supported_client_protocols

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel


def weighted_rank(entropy: str, identity: str, weight: int) -> float:
    """Exponential race gives proportional first choice and stable retry ordering."""
    # 经 int.from_bytes 取得 value，供 weighted_rank 后续步骤使用
    value = int.from_bytes(hashlib.sha256(f"{entropy}:{identity}".encode()).digest()[:8], "big")
    # 将 max、math.log、float、weight、value 交还调用方，作为 weighted_rank 的处理结果
    return -math.log((value + 1) / (2**64 + 1)) / max(1.0, float(weight))


# 定义异步函数 save_collection_route，接收 db, enterprise_id, collection_id, targets, actor_id
async def save_collection_route(db, enterprise_id: int, collection_id: int, targets: list[dict], actor_id: int):
    # 用 targets、len 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not targets or len(targets) > 100:
        # 终止 save_collection_route 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("collection_route_targets_required")
    # 按此处筛选与映射规则准备 ids，限定后续处理的数据范围
    ids = [target.get("pool_id") for target in targets]
    # 用 any、value、ids、isinstance、bool 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in ids):
        # 终止 save_collection_route 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("collection_route_target_invalid")
    # 用 len、ids、set 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(set(ids)) != len(ids):
        # 终止 save_collection_route 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("collection_route_target_duplicate")
    # Validate all target ownership in one current read, independent of target count.
    pools = {
        row.id: row
        for row in (
            await db.scalars(
                select(AccountPool)
                .where(AccountPool.id.in_(ids), AccountPool.enterprise_id == enterprise_id)
                .with_for_update(read=True)
            )
        ).all()
    }
    # 为 save_collection_route 固定 normalized 的成员与顺序，后续处理以此集合为边界
    normalized = []
    # 逐轮处理 enumerate、targets，使 save_collection_route 按声明的范围推进
    for index, target in enumerate(targets):
        # 经 pools.get 取得 pool，供 save_collection_route 后续步骤使用
        pool = pools.get(target["pool_id"])
        # 用 pool、pool.enterprise_id、enterprise_id、pool.provider_id、int 守住此处前置约束，不满足合法路径时立即拒绝继续
        if pool is None or pool.enterprise_id != enterprise_id or pool.provider_id != int(target["provider_id"]):
            # 终止 save_collection_route 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("collection_route_target_scope_mismatch")
        # 经 int 取得 weight，供 save_collection_route 后续步骤使用
        weight = int(target.get("weight", 1))
        # 用 weight 守住此处前置约束，不满足合法路径时立即拒绝继续
        if weight <= 0:
            # 终止 save_collection_route 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("collection_route_target_weight_invalid")
        # 通过 normalized.append 维护 save_collection_route 的阶段集合，使后续成员处理基于最新状态
        normalized.append(
            {
                "id": index + 1,
                "pool_id": pool.id,
                "provider_id": pool.provider_id,
                "priority": int(target.get("priority", 100)),
                "weight": weight,
            }
        )
    # 经 list 取得 policies，供 save_collection_route 后续步骤使用
    policies = list(
        (
            await db.scalars(
                select(RoutingPolicy)
                .where(
                    RoutingPolicy.enterprise_id == enterprise_id,
                    RoutingPolicy.collection_id == collection_id,
                    RoutingPolicy.status == "active",
                )
                .with_for_update()
            )
        ).all()
    )
    # 经 max 取得 previous，供 save_collection_route 后续步骤使用
    previous = max(policies, key=lambda row: row.revision, default=None)
    # 保存 revision 的阶段状态，供 save_collection_route 后续判断与输出复用
    revision = max((row.revision for row in policies), default=0) + 1
    # 逐轮处理 policies，使 save_collection_route 按声明的范围推进
    for row in policies:
        # 保存 row.status 的阶段状态，供 save_collection_route 后续判断与输出复用
        row.status = "retired"
    # 经 RoutingPolicy 取得 policy，供 save_collection_route 后续步骤使用
    policy = RoutingPolicy(
        enterprise_id=enterprise_id,
        scope_type="enterprise",
        scope_key=f"enterprise:{enterprise_id}",
        collection_id=collection_id,
        targets=normalized,
        code=previous.code if previous else f"collection-{collection_id}",
        name=previous.name if previous else f"Collection {collection_id}",
        revision=revision,
        # Collection edits replace targets, not the advanced policy's access restrictions.
        # The advanced editor may explicitly override these values on the new revision.
        enabled=previous.enabled if previous else True,
        priority=previous.priority if previous else 100,
        condition_type=previous.condition_type if previous else "default",
        condition_config=deepcopy(previous.condition_config) if previous else {},
        target_pool_id=normalized[0]["pool_id"],
        target_provider_id=normalized[0]["provider_id"],
        traffic_percent=previous.traffic_percent if previous else 100,
        status="active",
        published_at=datetime.now(UTC),
        published_by_user_id=actor_id,
    )
    # 通过 db.add 维护 save_collection_route 的阶段集合，使后续成员处理基于最新状态
    db.add(policy)
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 将 policy 交还调用方，作为 save_collection_route 的处理结果
    return policy


# 定义异步函数 resolve_collection_candidates，接收 session, enterprise_id, collection_id, policy, protoco…
async def resolve_collection_candidates(
    session, enterprise_id: int, collection_id: int, policy, protocol: str, entropy_key: str = ""
) -> list[dict]:
    # 异步调用完成后保留 collection，供 resolve_collection_candidates 后续步骤使用
    collection = await session.get(ModelCollection, collection_id)
    # 根据 collection、collection.enterprise_id、enterprise_id、collection.sta… 识别可提前完成的路径，避免继续执行后续步骤
    if collection is None or collection.enterprise_id != enterprise_id or collection.status != "active":
        # 将 此分支约定的值 交还调用方，作为 resolve_collection_candidates 的处理结果
        return []
    # 根据 policy.enterprise_id、enterprise_id、policy.collection_id、collecti… 识别可提前完成的路径，避免继续执行后续步骤
    if policy.enterprise_id != enterprise_id or policy.collection_id != collection_id or not policy.enabled:
        # 将 此分支约定的值 交还调用方，作为 resolve_collection_candidates 的处理结果
        return []
    # 用 len、policy.targets 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(policy.targets or []) > 100:
        # 终止 resolve_collection_candidates 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("collection_route_target_limit")
    # 经 sorted 取得 targets，供 resolve_collection_candidates 后续步骤使用
    targets = sorted(
        policy.targets or [],
        key=lambda t: (
            -int(t.get("priority", 100)),
            weighted_rank(entropy_key, f"target:{t['pool_id']}", int(t.get("weight", 1))),
        ),
    )
    # 按此处筛选与映射规则准备 pool_ids，限定后续处理的数据范围
    pool_ids = [int(t["pool_id"]) for t in targets]
    # 根据 pool_ids 识别可提前完成的路径，避免继续执行后续步骤
    if not pool_ids:
        # 将 此分支约定的值 交还调用方，作为 resolve_collection_candidates 的处理结果
        return []
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (
        await session.execute(
            select(
                # Read only routing evidence, without populating partial ORM identities.
                Bundle("source", ModelCollectionSource.id, ModelCollectionSource.endpoint_identity),
                Bundle(
                    "binding",
                    ProviderAccountModel.id,
                    ProviderAccountModel.remote_model_id,
                    ProviderAccountModel.endpoint_identity,
                    ProviderAccountModel.is_active,
                    ProviderAccountModel.is_manually_disabled,
                    ProviderAccountModel.discovery_status,
                ),
                Bundle(
                    "account",
                    ProviderAccount.id,
                    ProviderAccount.scope_key,
                    ProviderAccount.enterprise_id,
                    ProviderAccount.base_url,
                    ProviderAccount.credential_id,
                    ProviderAccount.credential_generation,
                    ProviderAccount.auth_scheme,
                    ProviderAccount.manual_status,
                    ProviderAccount.priority,
                    ProviderAccount.weight,
                    ProviderAccount.max_concurrency,
                    ProviderAccount.availability_mode,
                    ProviderAccount.unknown_usage_sla_seconds,
                ),
                Bundle(
                    "provider",
                    Provider.id,
                    Provider.scope_key,
                    Provider.api_base_url,
                    Provider.status,
                    Provider.provider_type,
                    Provider.adapter_config,
                ),
                Bundle("model", ProviderModel.id, ProviderModel.is_active, ProviderModel.availability_status),
                Bundle(
                    "membership",
                    AccountPoolMembership.enabled,
                    AccountPoolMembership.priority_override,
                    AccountPoolMembership.weight_override,
                ),
                Bundle("pool", AccountPool.id, AccountPool.provider_id, AccountPool.status, AccountPool.routing_policy),
            )
            .select_from(ModelCollectionSource)
            .join(ProviderAccountModel, ProviderAccountModel.id == ModelCollectionSource.account_model_binding_id)
            .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .join(ProviderModel, ProviderModel.id == ProviderAccountModel.provider_model_id)
            .join(AccountPoolMembership, AccountPoolMembership.account_id == ProviderAccount.id)
            .join(AccountPool, AccountPool.id == AccountPoolMembership.pool_id)
            .where(
                ModelCollectionSource.enterprise_id == enterprise_id,
                ModelCollectionSource.collection_id == collection_id,
                ModelCollectionSource.status == "active",
                ProviderAccountModel.enterprise_id == enterprise_id,
                ProviderAccountModel.is_active.is_(True),
                ProviderAccountModel.is_manually_disabled.is_(False),
                ProviderAccountModel.discovery_status == "available",
                ProviderAccount.manual_status == "enabled",
                Provider.status == "active",
                ProviderModel.is_active.is_(True),
                ProviderModel.availability_status == "available",
                AccountPool.status == "active",
                AccountPoolMembership.enabled.is_(True),
                ProviderAccount.enterprise_id == enterprise_id,
                Provider.enterprise_id == enterprise_id,
                AccountPool.enterprise_id == enterprise_id,
                AccountPoolMembership.enterprise_id == enterprise_id,
                AccountPool.id.in_(pool_ids),
            )
            .limit(200001)
        )
    ).all()
    # 用 len、rows 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(rows) > 200000:
        # 终止 resolve_collection_candidates 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("collection_candidate_limit")
    # 按此处筛选与映射规则准备 account_ids，限定后续处理的数据范围
    account_ids = {row[2].id for row in rows}
    # 用 len、account_ids 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(account_ids) > 2000:
        # 终止 resolve_collection_candidates 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("collection_candidate_limit")
    # 为 resolve_collection_candidates 固定 grouped 的成员与顺序，后续处理以此集合为边界
    grouped: dict[int, list[Any]] = {}
    # 逐轮处理 rows，使 resolve_collection_candidates 按声明的范围推进
    for row in rows:
        # 通过 grouped.setdefault(…).append 维护 resolve_collection_candidates 的阶段集合，使后续成员处理基于最新状态
        grouped.setdefault(row[6].id, []).append(row)
    # Only load-sensitive algorithms consume lease counts; actual dispatch still reserves a slot.
    load_account_ids = {row[2].id for row in rows if row[6].routing_policy in {"least_connections", "smart"}}
    # 为 resolve_collection_candidates 固定 leases 的成员与顺序，后续处理以此集合为边界
    leases = {}
    # 依据 load_account_ids 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
    if load_account_ids:
        # 经 dict 取得 leases，供 resolve_collection_candidates 后续步骤使用
        leases = dict(
            (
                await session.execute(
                    select(AccountLease.account_id, func.count(AccountLease.id))
                    .where(
                        AccountLease.enterprise_id == enterprise_id,
                        AccountLease.account_id.in_(load_account_ids),
                        AccountLease.released_at.is_(None),
                        AccountLease.expires_at > datetime.now(UTC),
                    )
                    .group_by(AccountLease.account_id)
                )
            ).all()
        )
    # Smart pools reuse the scheduler's capacity/freshness score from one bounded window read.
    smart_windows: dict[int, list[Any]] = {}
    # 按此处筛选与映射规则准备 smart_account_ids，限定后续处理的数据范围
    smart_account_ids = {row[2].id for row in rows if row[6].routing_policy == "smart"}
    # 依据 smart_account_ids 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
    if smart_account_ids:

        # 装配 Decimal 依赖，使 resolve_collection_candidates 使用标准接口完成其职责
        from decimal import Decimal

        # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
        from app.domains.supply.models import AccountQuotaWindow

        # 复用共享边界 app.domains.supply.scheduler_runtime.repository，避免在本模块复制其规则
        from app.domains.supply.scheduler_runtime.repository import _window_record

        # 按查询约定提取 windows，让后续逻辑区分空结果和实际记录
        windows = (
            await session.scalars(
                select(AccountQuotaWindow).where(
                    AccountQuotaWindow.enterprise_id == enterprise_id,
                    AccountQuotaWindow.account_id.in_(smart_account_ids),
                )
            )
        ).all()
        # 逐轮处理 windows，使 resolve_collection_candidates 按声明的范围推进
        for window in windows:
            # 通过 smart_windows.setdefault(…).append 维护 resolve_collection_candidates 的阶段集合，使后续成员处理基于最新状态
            smart_windows.setdefault(window.account_id, []).append(_window_record(window, Decimal("1")))
    # Reuse only facts from this result; no cache survives a request or transaction boundary.
    endpoint_identities = {}
    # 为 resolve_collection_candidates 固定 provider_protocols 的成员与顺序，后续处理以此集合为边界
    provider_protocols = {}
    # 为 scoring_at 捕获时间基准，后续时间比较复用这一时点
    scoring_at = datetime.now(UTC)
    # 为 resolve_collection_candidates 固定 (result, seen) 的成员与顺序，后续处理以此集合为边界
    result, seen = [], set()
    # 逐轮处理 targets，使 resolve_collection_candidates 按声明的范围推进
    for target in targets:
        # 为 resolve_collection_candidates 固定 qualified 的成员与顺序，后续处理以此集合为边界
        qualified = []
        # 逐轮处理 grouped.get、target，使 resolve_collection_candidates 按声明的范围推进
        for source, binding, account, provider, model, membership, pool in grouped.get(target["pool_id"], []):
            # 依据 pool.id、provider.id、pool.provider_id、target 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            if pool.id != target["pool_id"] or provider.id != target["provider_id"] or pool.provider_id != provider.id:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 model.is_active、model.availability_status 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            if not model.is_active or model.availability_status not in {"available", "unknown"}:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 binding.is_manually_disabled、binding.is_active、binding.discovery… 区分处理路径，保证 resolve_collection_candida…
            if not binding.is_active or binding.is_manually_disabled or binding.discovery_status != "available":
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 为 resolve_collection_candidates 固定 endpoint_key 的成员与顺序，后续处理以此集合为边界
            endpoint_key = (account.id, provider.id)
            # 依据 endpoint_key、endpoint_identities 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            if endpoint_key not in endpoint_identities:
                # 经 binding_endpoint_identity 取得 endpoint_identities[endpoint_key]，供 resolve_collection_candidates 后续步骤…
                endpoint_identities[endpoint_key] = binding_endpoint_identity(account, provider)
            # 依据 source.endpoint_identity、binding.endpoint_identity、endpoint_iden… 区分处理路径，保证 resolve_collection_candida…
            if (
                source.endpoint_identity != binding.endpoint_identity
                or binding.endpoint_identity != endpoint_identities[endpoint_key]
            ):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 account.manual_status、provider.status、pool.status、membership.ena… 区分处理路径，保证 resolve_collection_candida…
            if (
                account.manual_status != "enabled"
                or provider.status != "active"
                or pool.status != "active"
                or not membership.enabled
            ):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 依据 provider.id、provider_protocols 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            if provider.id not in provider_protocols:
                # 经 supported_client_protocols 取得 provider_protocols[provider.id]，供 resolve_collection_candidates 后续步骤使用
                provider_protocols[provider.id] = supported_client_protocols(
                    provider.provider_type, provider.adapter_config
                )
            # 依据 protocol、provider_protocols、provider.id 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            if protocol not in provider_protocols[provider.id]:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 保存 priority 的阶段状态，供 resolve_collection_candidates 后续判断与输出复用
            priority = membership.priority_override if membership.priority_override is not None else account.priority
            # 保存 weight 的阶段状态，供 resolve_collection_candidates 后续判断与输出复用
            weight = membership.weight_override if membership.weight_override is not None else account.weight
            # 为 resolve_collection_candidates 固定 order 的成员与顺序，后续处理以此集合为边界
            order: tuple[Any, ...] = (priority, account.id)
            # 依据 pool.routing_policy 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            if pool.routing_policy == "weighted":
                # 为 resolve_collection_candidates 固定 order 的成员与顺序，后续处理以此集合为边界
                order = (weighted_rank(entropy_key, f"account:{account.id}", weight), account.id)
            # 依据 pool.routing_policy 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            elif pool.routing_policy == "least_connections":
                # 为 resolve_collection_candidates 固定 order 的成员与顺序，后续处理以此集合为边界
                order = (leases.get(account.id, 0) / max(1, account.max_concurrency), priority, account.id)
            # 依据 pool.routing_policy 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            elif pool.routing_policy == "smart":

                # 装配 Decimal 依赖，使 resolve_collection_candidates 使用标准接口完成其职责
                from decimal import Decimal

                # 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
                from app.domains.supply.scheduler_runtime.contracts import CandidateFacts, SchedulingRequest

                # 复用共享边界 app.domains.supply.scheduler_runtime.scheduler，避免在本模块复制其规则
                from app.domains.supply.scheduler_runtime.scheduler import SupplyScheduler

                # 经 CandidateFacts 取得 facts，供 resolve_collection_candidates 后续步骤使用
                facts = CandidateFacts(
                    scope_key=account.scope_key,
                    pool_id=pool.id,
                    provider_id=provider.id,
                    account_id=account.id,
                    priority=priority,
                    weight=weight,
                    active_lease_count=leases.get(account.id, 0),
                    max_concurrency=account.max_concurrency,
                    windows=tuple(smart_windows.get(account.id, ())),
                )
                # 经 SchedulingRequest 取得 request，供 resolve_collection_candidates 后续步骤使用
                request = SchedulingRequest(
                    scope_key=account.scope_key,
                    enterprise_id=enterprise_id,
                    pool_id=pool.id,
                    # Score with an internal token; preserve the exact remote name in the candidate below.
                    requested_model=f"collection-{collection_id}",
                    # Scoring reads relative window facts, not this estimate; keep the request contract positive.
                    estimated_quota_eq=Decimal("1"),
                    now=scoring_at,
                    collection_id=collection_id,
                )

                # 复用共享边界 app.domains.supply.scheduler_runtime.repository，避免在本模块复制其规则
                from app.domains.supply.scheduler_runtime.repository import SqlAlchemySupplySchedulerRepository

                # 为 resolve_collection_candidates 固定 order 的成员与顺序，后续处理以此集合为边界
                order = (
                    -SupplyScheduler(SqlAlchemySupplySchedulerRepository(session))._score(facts, request).total,
                    account.id,
                )
            # 通过 qualified.append 维护 resolve_collection_candidates 的阶段集合，使后续成员处理基于最新状态
            qualified.append(
                (
                    (*order, source.id),
                    {
                        "provider_id": provider.id,
                        "provider_scope_key": provider.scope_key,
                        "provider_account_id": account.id,
                        "account_scope_key": account.scope_key,
                        "provider_model_id": model.id,
                        "provider_model_name": binding.remote_model_id,
                        "served_collection_id": collection_id,
                        "protocol": protocol,
                        "account_model_binding_id": binding.id,
                        "collection_source_id": source.id,
                        "endpoint_identity": binding.endpoint_identity,
                        "target_id": target.get("id", target["pool_id"]),
                        "target_pool_id": pool.id,
                        "priority": priority,
                        "max_concurrency": account.max_concurrency,
                        "availability_mode": account.availability_mode,
                        "unknown_usage_sla_seconds": account.unknown_usage_sla_seconds,
                    },
                )
            )
        # 逐轮处理 sorted、qualified、item，使 resolve_collection_candidates 按声明的范围推进
        for _, candidate in sorted(qualified, key=lambda item: item[0]):
            # 依据 seen、candidate 区分处理路径，保证 resolve_collection_candidates 只执行适用分支
            if candidate["provider_account_id"] not in seen:
                # 通过 seen.add 维护 resolve_collection_candidates 的阶段集合，使后续成员处理基于最新状态
                seen.add(candidate["provider_account_id"])
                # 通过 result.append 维护 resolve_collection_candidates 的阶段集合，使后续成员处理基于最新状态
                result.append(candidate)
    # 将 result 交还调用方，作为 resolve_collection_candidates 的处理结果
    return result


async def validate_frozen_collection_candidate(
    session, enterprise_id: int, collection_id: int, candidate: dict
) -> bool:
    """Revoke removed sources immediately while allowing ordinary route edits."""
    # 异步调用完成后保留 collection，供 validate_frozen_collection_candidate 后续步骤使用
    collection = await session.get(
        ModelCollection, collection_id, populate_existing=True, with_for_update={"read": True}
    )
    # 根据 collection、collection.enterprise_id、enterprise_id、collection.sta… 识别可提前完成的路径，避免继续执行后续步骤
    if collection is None or collection.enterprise_id != enterprise_id or collection.status != "active":
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 异步调用完成后保留 source，供 validate_frozen_collection_candidate 后续步骤使用
    source = await session.get(
        ModelCollectionSource,
        candidate.get("collection_source_id"),
        populate_existing=True,
        with_for_update={"read": True},
    )
    # 异步调用完成后保留 binding，供 validate_frozen_collection_candidate 后续步骤使用
    binding = await session.get(
        ProviderAccountModel,
        candidate.get("account_model_binding_id"),
        populate_existing=True,
        with_for_update={"read": True},
    )
    # 异步调用完成后保留 account，供 validate_frozen_collection_candidate 后续步骤使用
    account = await session.get(
        ProviderAccount, candidate.get("provider_account_id"), populate_existing=True, with_for_update={"read": True}
    )
    # 异步调用完成后保留 provider，供 validate_frozen_collection_candidate 后续步骤使用
    provider = await session.get(
        Provider, candidate.get("provider_id"), populate_existing=True, with_for_update={"read": True}
    )
    # 异步调用完成后保留 pool，供 validate_frozen_collection_candidate 后续步骤使用
    pool = await session.get(
        AccountPool, candidate.get("target_pool_id"), populate_existing=True, with_for_update={"read": True}
    )
    # 根据 any、row、row.enterprise_id、enterprise_id、source 识别可提前完成的路径，避免继续执行后续步骤
    if any(row is None or row.enterprise_id != enterprise_id for row in (source, binding, account, provider, pool)):
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 根据 source.collection_id、collection_id、source.status、source.account_… 识别可提前完成的路径，避免继续执行后续步骤
    if (
        source.collection_id != collection_id
        or source.status != "active"
        or source.account_model_binding_id != binding.id
    ):
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 根据 binding.provider_account_id、account.id、binding.provider_model_id… 识别可提前完成的路径，避免继续执行后续步骤
    if (
        binding.provider_account_id != account.id
        or binding.provider_model_id != candidate.get("provider_model_id")
        or binding.provider_id != provider.id
        or account.provider_id != provider.id
        or pool.provider_id != provider.id
    ):
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 根据 binding.is_manually_disabled、binding.is_active、binding.discovery… 识别可提前完成的路径，避免继续执行后续步骤
    if not binding.is_active or binding.is_manually_disabled or binding.discovery_status != "available":
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 根据 account.manual_status、provider.status、pool.status 识别可提前完成的路径，避免继续执行后续步骤
    if account.manual_status != "enabled" or provider.status != "active" or pool.status != "active":
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 根据 source.endpoint_identity、binding.endpoint_identity、candidate.get… 识别可提前完成的路径，避免继续执行后续步骤
    if not (
        candidate.get("endpoint_identity")
        == source.endpoint_identity
        == binding.endpoint_identity
        == binding_endpoint_identity(account, provider)
    ):
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 异步调用完成后保留 model，供 validate_frozen_collection_candidate 后续步骤使用
    model = await session.get(
        ProviderModel, binding.provider_model_id, populate_existing=True, with_for_update={"read": True}
    )
    # A concurrent availability change must override the earlier prefilter and the transaction's old RR view.
    if (
        model is None
        or model.provider_id != provider.id
        or not model.is_active
        or model.availability_status != "available"
    ):
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 经 candidate.get 取得 protocol，供 validate_frozen_collection_candidate 后续步骤使用
    protocol = candidate.get("protocol")
    # 根据 protocol、supported_client_protocols、provider.provider_type、provi… 识别可提前完成的路径，避免继续执行后续步骤
    if protocol and protocol not in supported_client_protocols(provider.provider_type, provider.adapter_config):
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 根据 binding.remote_model_id、candidate.get 识别可提前完成的路径，避免继续执行后续步骤
    if candidate.get("provider_model_name") != binding.remote_model_id:
        # 将 此分支约定的值 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
        return False
    # 异步调用完成后保留 membership，供 validate_frozen_collection_candidate 后续步骤使用
    membership = await session.scalar(
        select(AccountPoolMembership.id)
        .where(
            AccountPoolMembership.enterprise_id == enterprise_id,
            AccountPoolMembership.pool_id == pool.id,
            AccountPoolMembership.account_id == account.id,
            AccountPoolMembership.enabled.is_(True),
        )
        .with_for_update(read=True)
    )
    # 将 membership 交还调用方，作为 validate_frozen_collection_candidate 的处理结果
    return membership is not None


async def candidate_account_available(session, account, now=None) -> bool:
    """Known exhausted/stale authority blocks dispatch; an unsupported balance API is not required."""

    # 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
    from app.domains.supply.models import AccountQuotaWindow

    # 保存 now 的阶段状态，供 candidate_account_available 后续判断与输出复用
    now = now or datetime.now(UTC)
    # 经 now.replace 取得 naive_now，供 candidate_account_available 后续步骤使用
    naive_now = now.replace(tzinfo=None)
    # 根据 account.manual_status 识别可提前完成的路径，避免继续执行后续步骤
    if account.manual_status != "enabled":
        # 将 此分支约定的值 交还调用方，作为 candidate_account_available 的处理结果
        return False
    # 根据 account.availability_mode 识别可提前完成的路径，避免继续执行后续步骤
    if account.availability_mode == "unlimited":
        # 将 此分支约定的值 交还调用方，作为 candidate_account_available 的处理结果
        return True
    # 按查询约定提取 windows，让后续逻辑区分空结果和实际记录
    windows = (
        await session.scalars(
            select(AccountQuotaWindow)
            .where(
                AccountQuotaWindow.enterprise_id == account.enterprise_id, AccountQuotaWindow.account_id == account.id
            )
            .with_for_update(read=True)
        )
    ).all()
    # 根据 windows 识别可提前完成的路径，避免继续执行后续步骤
    if not windows:
        # 将 account.availability_mode、account.quota_source_id 交还调用方，作为 candidate_account_available 的处理结果
        return account.availability_mode != "quota_windows" and account.quota_source_id is None
    # 逐轮处理 windows，使 candidate_account_available 按声明的范围推进
    for window in windows:
        # 根据 window.status 识别可提前完成的路径，避免继续执行后续步骤
        if window.status not in {"available", "warning"}:
            # 将 此分支约定的值 交还调用方，作为 candidate_account_available 的处理结果
            return False
        # 根据 window.stale_at、naive_now、window.stale_at.replace 识别可提前完成的路径，避免继续执行后续步骤
        if window.stale_at is not None and window.stale_at.replace(tzinfo=None) <= naive_now:
            # 将 此分支约定的值 交还调用方，作为 candidate_account_available 的处理结果
            return False
        # 根据 window.remaining_value 识别可提前完成的路径，避免继续执行后续步骤
        if window.remaining_value is not None and window.remaining_value <= 0:
            # 将 此分支约定的值 交还调用方，作为 candidate_account_available 的处理结果
            return False
    # 将 此分支约定的值 交还调用方，作为 candidate_account_available 的处理结果
    return True


async def pool_capabilities(session, pools) -> dict[int, list[dict]]:
    """Pool coverage is a projection of confirmed account bindings, never an editable claim."""
    # 根据 pools 识别可提前完成的路径，避免继续执行后续步骤
    if not pools:
        # 将 此分支约定的值 交还调用方，作为 pool_capabilities 的处理结果
        return {}
    # 按此处筛选与映射规则准备 owners，限定后续处理的数据范围
    owners = {pool.id: pool.enterprise_id for pool in pools}
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (
        await session.execute(
            select(AccountPoolMembership.pool_id, ProviderAccountModel, ProviderAccount, Provider)
            .join(ProviderAccount, ProviderAccount.id == AccountPoolMembership.account_id)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .join(ProviderAccountModel, ProviderAccountModel.provider_account_id == ProviderAccount.id)
            .join(ProviderModel, ProviderModel.id == ProviderAccountModel.provider_model_id)
            .where(
                AccountPoolMembership.pool_id.in_(owners),
                AccountPoolMembership.enabled.is_(True),
                ProviderAccount.manual_status == "enabled",
                Provider.status == "active",
                ProviderModel.is_active.is_(True),
                ProviderAccountModel.is_active.is_(True),
                ProviderAccountModel.is_manually_disabled.is_(False),
                ProviderAccountModel.discovery_status == "available",
            )
        )
    ).all()
    # 为 pool_capabilities 固定 counts 的成员与顺序，后续处理以此集合为边界
    counts: dict[int, dict[str, set[int]]] = {}
    # 逐轮处理 rows，使 pool_capabilities 按声明的范围推进
    for pool_id, binding, account, provider in rows:
        # 依据 account.enterprise_id、binding.enterprise_id、owners、pool_id 区分处理路径，保证 pool_capabilities 只执行适用分支
        if account.enterprise_id != owners[pool_id] or binding.enterprise_id != owners[pool_id]:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 依据 binding.endpoint_identity、binding_endpoint_identity、account、prov… 区分处理路径，保证 pool_capabilities 只执行适用分支
        if binding.endpoint_identity != binding_endpoint_identity(account, provider):
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 通过 counts.setdefault(…).setdefault(…).add 维护 pool_capabilities 的阶段集合，使后续成员处理基于最新状态
        counts.setdefault(pool_id, {}).setdefault(binding.remote_model_id, set()).add(account.id)
    # 将 pool_id、model、models、counts.items、len 交还调用方，作为 pool_capabilities 的处理结果
    return {
        pool_id: [
            {"remote_model_id": model, "qualified_account_count": len(accounts)}
            for model, accounts in sorted(models.items())
        ]
        for pool_id, models in counts.items()
    }


async def explain_collection_exclusions(session, enterprise_id, collection_id, policy, protocol):
    """Read-only diagnostics expose explicit source exclusions without credentials or endpoints."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import and_

    # 按此处筛选与映射规则准备 targets，限定后续处理的数据范围
    targets = {int(row["pool_id"]): int(row["provider_id"]) for row in policy.targets or []}
    # 根据 targets 识别可提前完成的路径，避免继续执行后续步骤
    if not targets:
        # 将 此分支约定的值 交还调用方，作为 explain_collection_exclusions 的处理结果
        return [{"reason": "route_targets_missing"}]
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (
        await session.execute(
            select(
                ModelCollectionSource,
                ProviderAccountModel,
                ProviderAccount,
                Provider,
                ProviderModel,
                AccountPoolMembership,
                AccountPool,
            )
            .join(ProviderAccountModel, ProviderAccountModel.id == ModelCollectionSource.account_model_binding_id)
            .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .join(ProviderModel, ProviderModel.id == ProviderAccountModel.provider_model_id)
            .outerjoin(
                AccountPoolMembership,
                and_(
                    AccountPoolMembership.account_id == ProviderAccount.id, AccountPoolMembership.pool_id.in_(targets)
                ),
            )
            .outerjoin(AccountPool, AccountPool.id == AccountPoolMembership.pool_id)
            .where(
                ModelCollectionSource.enterprise_id == enterprise_id,
                ModelCollectionSource.collection_id == collection_id,
            )
            .limit(200001)
        )
    ).all()
    # 用 len、rows 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(rows) > 200000:
        # 终止 explain_collection_exclusions 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("collection_candidate_limit")
    # 为 explain_collection_exclusions 固定 reasons 的成员与顺序，后续处理以此集合为边界
    reasons = []
    # 逐轮处理 rows，使 explain_collection_exclusions 按声明的范围推进
    for source, binding, account, provider, model, membership, pool in rows:
        # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
        reason = None
        # 依据 any、row.enterprise_id、enterprise_id、binding、account 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        if any(row.enterprise_id != enterprise_id for row in (binding, account, provider)):
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "source_scope_mismatch"
        # 依据 source.status 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        elif source.status != "active":
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "collection_source_disabled"
        # 依据 binding.is_manually_disabled 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        elif binding.is_manually_disabled:
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "account_model_manually_disabled"
        # 依据 binding.is_active、binding.discovery_status 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        elif not binding.is_active or binding.discovery_status != "available":
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "account_model_confirmation_required"
        # 依据 source.endpoint_identity、binding.endpoint_identity、binding_endpo… 区分处理路径，保证 explain_collection_exclusions …
        elif (
            source.endpoint_identity != binding.endpoint_identity
            or binding.endpoint_identity != binding_endpoint_identity(account, provider)
        ):
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "account_model_identity_changed"
        # 依据 model.is_active、model.availability_status 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        elif not model.is_active or model.availability_status != "available":
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "provider_model_unavailable"
        # 依据 account.manual_status 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        elif account.manual_status != "enabled":
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "account_disabled"
        # 依据 provider.status 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        elif provider.status != "active":
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "provider_disabled"
        # 依据 membership、membership.enabled 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        elif membership is None or not membership.enabled:
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "explicit_target_membership_missing"
        # 依据 pool、pool.enterprise_id、enterprise_id、pool.status、provider.id 区分处理路径，保证 explain_collection_exclusions 只执行适…
        elif (
            pool is None
            or pool.enterprise_id != enterprise_id
            or pool.status != "active"
            or targets.get(pool.id) != provider.id
        ):
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "target_pool_unavailable"
        # 依据 protocol、supported_client_protocols、provider.provider_type、provi… 区分处理路径，保证 explain_collection_exclusions …
        elif protocol not in supported_client_protocols(provider.provider_type, provider.adapter_config):
            # 保存 reason 的阶段状态，供 explain_collection_exclusions 后续判断与输出复用
            reason = "protocol_not_supported"
        # 依据 reason 区分处理路径，保证 explain_collection_exclusions 只执行适用分支
        if reason:
            # 通过 reasons.append 维护 explain_collection_exclusions 的阶段集合，使后续成员处理基于最新状态
            reasons.append(
                {
                    "collection_source_id": source.id,
                    "account_model_binding_id": binding.id,
                    "provider_account_id": account.id,
                    "target_pool_id": pool.id if pool else None,
                    "reason": reason,
                }
            )
    # 将 reasons 交还调用方，作为 explain_collection_exclusions 的处理结果
    return reasons
