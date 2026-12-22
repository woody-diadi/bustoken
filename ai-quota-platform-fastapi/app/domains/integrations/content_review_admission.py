"""Shared account concurrency for independent local content-review calls.

The review ledger remains separate from client inference accounting. Local nodes
have unlimited procurement mode; finite windows require an explicit review
liability contract and are rejected rather than bypassed or charged as a client.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 content_review_admission 使用标准接口完成其职责
import asyncio

# 装配 asynccontextmanager 依赖，使 content_review_admission 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 UTC, datetime, timedelta 依赖，使 content_review_admission 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 content_review_admission 使用标准接口完成其职责
import hashlib

# 装配 cast 依赖，使 content_review_admission 使用标准接口完成其职责
from typing import cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import candidate_account_available, validate_frozen_collection_candidate

# 复用共享边界 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LOCAL_PROVIDER_TYPES

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowGuardrailPolicy, Provider, ProviderAccount

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import AccountLeaseCapacityError, AcquireAccountLeaseCommand

# 复用共享边界 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import AccountLeaseManager, SqlAlchemyAccountLeaseRepository

# 复用共享边界 app.domains.supply.scheduler_runtime.redis_account_slots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.redis_account_slots import AsyncRedisEval, RedisAccountLeaseSlotBackend

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis


@asynccontextmanager
async def review_dispatch_capacity(
    *,
    candidate: dict,
    enterprise_id: int,
    collection_id: int,
    call_id: str,
    timeout_ms: int,
    alternatives: list[dict] | None = None,
):
    """Acquire the same real-account slots used by normal requests, after review dedupe."""
    # 经 RedisAccountLeaseSlotBackend 取得 backend，供 review_dispatch_capacity 后续步骤使用
    backend = RedisAccountLeaseSlotBackend(cast(AsyncRedisEval, await get_redis()))
    # 保存 grant 的阶段状态，供 review_dispatch_capacity 后续判断与输出复用
    grant = None
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 保存 request_id 的阶段状态，供 review_dispatch_capacity 后续判断与输出复用
    request_id = f"review:{call_id}"
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保存 selected 的阶段状态，供 review_dispatch_capacity 后续判断与输出复用
        selected = candidate
        # 保存 failure 的阶段状态，供 review_dispatch_capacity 后续判断与输出复用
        failure = None
        # 经 set 取得 seen，供 review_dispatch_capacity 后续步骤使用
        seen = set()
        # 逐轮处理 candidate、alternatives，使 review_dispatch_capacity 按声明的范围推进
        for selected in [candidate, *(alternatives or [])]:
            # 依据 seen、selected 区分处理路径，保证 review_dispatch_capacity 只执行适用分支
            if selected["provider_account_id"] in seen:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 通过 seen.add 维护 review_dispatch_capacity 的阶段集合，使后续成员处理基于最新状态
            seen.add(selected["provider_account_id"])
            # 保存 candidate 的阶段状态，供 review_dispatch_capacity 后续判断与输出复用
            candidate = selected
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
                async with async_session() as session:
                    # Current locking reads fence source removal, endpoint drift and account disablement.
                    if not await validate_frozen_collection_candidate(session, enterprise_id, collection_id, candidate):
                        # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
                        raise ValueError("content_local_model_unavailable")
                    # 异步调用完成后保留 account，供 review_dispatch_capacity 后续步骤使用
                    account = await session.get(ProviderAccount, candidate["provider_account_id"])
                    # 异步调用完成后保留 provider，供 review_dispatch_capacity 后续步骤使用
                    provider = await session.get(Provider, candidate["provider_id"])
                    # 用 account、provider 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if account is None or provider is None:
                        # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
                        raise ValueError("content_local_model_unavailable")
                    # 用 provider.provider_type、LOCAL_PROVIDER_TYPES 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if provider.provider_type not in LOCAL_PROVIDER_TYPES:
                        # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
                        raise ValueError("content_review_local_provider_required")
                    # 用 candidate_account_available、session、account、now 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if not await candidate_account_available(session, account, now):
                        # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
                        raise ValueError("content_review_account_unavailable")
                    # 异步调用完成后保留 finite_policy，供 review_dispatch_capacity 后续步骤使用
                    finite_policy = await session.scalar(
                        select(AccountWindowGuardrailPolicy.id)
                        .where(
                            AccountWindowGuardrailPolicy.enterprise_id == enterprise_id,
                            AccountWindowGuardrailPolicy.account_id == account.id,
                            AccountWindowGuardrailPolicy.enabled.is_(True),
                        )
                        .limit(1)
                    )
                    # 用 account.availability_mode、finite_policy 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if account.availability_mode != "unlimited" or finite_policy is not None:
                        # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
                        raise ValueError("content_review_window_liability_not_configured")
                    # 经 AccountLeaseManager 取得 manager，供 review_dispatch_capacity 后续步骤使用
                    manager = AccountLeaseManager(SqlAlchemyAccountLeaseRepository(session), slot_backend=backend)
                    # 异步调用完成后保留 grant，供 review_dispatch_capacity 后续步骤使用
                    grant = await manager.acquire(
                        AcquireAccountLeaseCommand(
                            enterprise_id=enterprise_id,
                            scope_key=account.scope_key,
                            account_id=account.id,
                            request_id=request_id,
                            attempt_no=1,
                            lease_id=hashlib.sha256(f"{request_id}:{account.id}".encode()).hexdigest(),
                            max_concurrency=account.max_concurrency,
                            now=now,
                            expires_at=now + timedelta(milliseconds=timeout_ms, seconds=30),
                        )
                    )
                    # 提交事务，使本次数据库变更生效
                    await session.commit()
                # 结束当前循环，继续执行循环后的步骤
                break
            # 捕获此处列出的异常，按该分支的规则处理失败
            except AccountLeaseCapacityError as exc:
                # 保存 failure 的阶段状态，供 review_dispatch_capacity 后续判断与输出复用
                failure = exc
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
        # 依据 grant 区分处理路径，保证 review_dispatch_capacity 只执行适用分支
        if grant is None:
            # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure is not None:
                # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
                raise failure
            # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("content_review_account_unavailable")
        # HTTP transport enforces timeout_ms; the lease grace covers cancellation/cleanup latency.
        yield selected
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 grant 区分处理路径，保证 review_dispatch_capacity 只执行适用分支
        if grant is not None:

            # 定义异步函数 release，封装此处处理步骤
            async def release():
                # 将数据库操作限定在 async_session() 的生命周期内，由上下文完成退出处理
                async with async_session() as session:
                    # 经 AccountLeaseManager 取得 manager，供 release 后续步骤使用
                    manager = AccountLeaseManager(SqlAlchemyAccountLeaseRepository(session), slot_backend=backend)
                    # 等待 manager.release 完成 release 此阶段的边界操作
                    await manager.release(grant, now=datetime.now(UTC))
                    # 提交事务，使本次数据库变更生效
                    await session.commit()

            # Cancellation must not strand a live slot; backend failure still expires by its fenced TTL.
            cleanup = asyncio.create_task(release())
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 等待 asyncio.shield 完成 review_dispatch_capacity 此阶段的边界操作
                await asyncio.shield(cleanup)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except asyncio.CancelledError:
                # 求值 await cleanup
                await cleanup
                # 终止 review_dispatch_capacity 此条失败路径，将异常交给调用方决定后续处理
                raise


async def validate_review_configuration(session, *, enterprise_id: int, collection_id: int, pool):
    """Reject unsupported review liabilities while publishing the policy, before any upstream call."""

    # 装配 SimpleNamespace 依赖，使 validate_review_configuration 使用标准接口完成其职责
    from types import SimpleNamespace

    # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
    from app.domains.supply.collection_candidates import resolve_collection_candidates

    # 经 SimpleNamespace 取得 route，供 validate_review_configuration 后续步骤使用
    route = SimpleNamespace(
        enterprise_id=enterprise_id,
        collection_id=collection_id,
        enabled=True,
        targets=[{"pool_id": pool.id, "provider_id": pool.provider_id}],
    )
    # 异步调用完成后保留 candidates，供 validate_review_configuration 后续步骤使用
    candidates = await resolve_collection_candidates(session, enterprise_id, collection_id, route, "openai_chat")
    # 用 candidates 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not candidates:
        # 终止 validate_review_configuration 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("content_local_model_unavailable")
    # 按此处筛选与映射规则准备 ids，限定后续处理的数据范围
    ids = {row["provider_account_id"] for row in candidates}
    # 按查询约定提取 accounts，让后续逻辑区分空结果和实际记录
    accounts = (
        await session.scalars(
            select(ProviderAccount, Provider)
            .join(Provider, Provider.id == ProviderAccount.provider_id)
            .where(ProviderAccount.id.in_(ids))
        )
    ).all()
    # 用 any、account.availability_mode、accounts 守住此处前置约束，不满足合法路径时立即拒绝继续
    if any(account.availability_mode != "unlimited" for account in accounts):
        # 终止 validate_review_configuration 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("content_review_window_liability_not_configured")
    # 异步调用完成后保留 finite_policy，供 validate_review_configuration 后续步骤使用
    finite_policy = await session.scalar(
        select(AccountWindowGuardrailPolicy.id)
        .where(
            AccountWindowGuardrailPolicy.enterprise_id == enterprise_id,
            AccountWindowGuardrailPolicy.account_id.in_(ids),
            AccountWindowGuardrailPolicy.enabled.is_(True),
        )
        .limit(1)
    )
    # 用 finite_policy 守住此处前置约束，不满足合法路径时立即拒绝继续
    if finite_policy is not None:
        # 终止 validate_review_configuration 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("content_review_window_liability_not_configured")
    # 异步调用完成后保留 provider，供 validate_review_configuration 后续步骤使用
    provider = await session.get(Provider, pool.provider_id)
    # 用 provider、provider.provider_type、LOCAL_PROVIDER_TYPES 守住此处前置约束，不满足合法路径时立即拒绝继续
    if provider is None or provider.provider_type not in LOCAL_PROVIDER_TYPES:
        # 终止 validate_review_configuration 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("content_review_local_provider_required")
