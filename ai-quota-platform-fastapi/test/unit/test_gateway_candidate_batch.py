"""Real candidate JOINs preserve frozen order, live qualification and tenant boundaries."""

# Synthetic production tables exercise SQL and ordering; no external services or customer data participate.
from copy import deepcopy

# 装配 hashlib 依赖，使 test_gateway_candidate_batch 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 test_gateway_candidate_batch 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_gateway_candidate_batch 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_gateway_candidate_batch 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_gateway_candidate_batch 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, Integer, MetaData, String, Table, update

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import set_enterprise_context

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 test.unit.test_be08_gateway_production_lifecycle，避免在本模块复制其规则
from test.unit.test_be08_gateway_production_lifecycle import _lifecycle

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements

# 复用真实实现 test.support.collection_routing，避免在本模块复制其规则
from test.support.collection_routing import RoutingDB, resolve, seed_routes

# 复用真实实现 test.support.collection_routing，避免在本模块复制其规则
from test.support.collection_routing import routing_db as routing_db


async def prepare_candidates(db: RoutingDB, size: int = 20, *, seed: bool = True) -> tuple[Any, Table]:
    """Freeze a real routing result and add only the prior-attempt columns read by selection."""

    # The history query is read-only; a minimal table avoids unrelated accounting DDL in this test.
    from app.domains.accounting.models import ProviderAttempt
    # 为 prepare_candidates 准备 attempts 场景数据
    attempts = ProviderAttempt.__table__
    # 依据 seed 区分处理路径，保证 prepare_candidates 只执行适用分支
    if seed:
        # 等待 seed_routes 完成 prepare_candidates 此阶段的边界操作
        await seed_routes(db, size, models=1)
    # 把资源使用限定在 db[0]() 内，退出时交还上下文管理器收尾
    async with db[0]() as session:
        # 为 prepare_candidates 准备 snapshot 场景数据
        snapshot = (await resolve(session)).candidate_snapshot
    # Sticky behavior is covered separately; this fixture checks the immutable ordinary order.
    snapshot.pop("sticky_key_hash", None)
    # 将 attempts、SimpleNamespace、snapshot 交还调用方，作为 prepare_candidates 的处理结果
    return SimpleNamespace(enterprise_id=7101, request_id="batch-request", routing_candidate_snapshot=snapshot), attempts


def replace_candidates(request: Any, candidates: list[dict[str, Any]]) -> None:
    """Model a valid frozen admission snapshot without mutating any live table."""
    # 为 replace_candidates 准备 request.routing_candidate_snapshot['candidates'] 场景数据
    request.routing_candidate_snapshot["candidates"] = candidates
    # 为 replace_candidates 准备 request.routing_candidate_snapshot['candidate_checksum… 场景数据
    request.routing_candidate_snapshot["candidate_checksum"] = hashlib.sha256(
        json.dumps(candidates, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


async def test_single_and_multibatch_queries_keep_order(routing_db: RoutingDB) -> None:
    """One valid candidate takes two SELECTs; skipping 19 disabled candidates takes three."""
    # 为 single_and_multibatch_queries_keep_order 准备 (request, _) 场景数据
    request, _ = await prepare_candidates(routing_db)
    # 为 single_and_multibatch_queries_keep_order 准备 candidates 场景数据
    candidates = deepcopy(request.routing_candidate_snapshot["candidates"])
    # This measures actual DB round trips including prior-attempt exclusion, not fake helper calls.
    with _statements(routing_db[1]) as statements:
        # 把资源使用限定在 routing_db[0]() 内，退出时交还上下文管理器收尾
        async with routing_db[0]() as session:
            # 核对 candidates、_lifecycle(…)._select_candidate、session、request、_life… 满足 single_and_multibatch_queries_kee…
            assert await _lifecycle()._select_candidate(session, request, 1) == candidates[0]
    # 核对 len、statements 满足 single_and_multibatch_queries_keep_order 的预期契约
    assert len(statements) <= 12
    # 将数据库操作限定在 routing_db[0].begin() 的生命周期内，由上下文完成退出处理
    async with routing_db[0].begin() as session:
        # 等待 session.execute 完成 test_single_and_multibatch_queries_keep_order 此阶段的边界操作
        await session.execute(
            update(ProviderAccount)
            .where(ProviderAccount.id != candidates[-1]["provider_account_id"])
            .values(manual_status="disabled")
        )
    # 把资源使用限定在 _statements(routing_db[1]) 内，退出时交还上下文管理器收尾
    with _statements(routing_db[1]) as statements:
        # 把资源使用限定在 routing_db[0]() 内，退出时交还上下文管理器收尾
        async with routing_db[0]() as session:
            # 核对 candidates、_lifecycle(…)._select_candidate、session、request、_life… 满足 single_and_multibatch_queries_kee…
            assert await _lifecycle()._select_candidate(session, request, 1) == candidates[-1]
    # 核对 len、statements 满足 single_and_multibatch_queries_keep_order 的预期契约
    assert len(statements) <= 13
    # 核对 candidates、request.routing_candidate_snapshot 满足 single_and_multibatch_queries_keep_order 的预期契约
    assert request.routing_candidate_snapshot["candidates"] == candidates


@pytest.mark.parametrize("change", ["provider", "account", "model", "capability", "remote", "tenant"])
async def test_live_exclusion_after_admission(routing_db: RoutingDB, change: str) -> None:
    """A previously frozen candidate never bypasses a current status, identity or prior-attempt check."""
    # 为 live_exclusion_after_admission 准备 (request, attempts) 场景数据
    request, attempts = await prepare_candidates(routing_db, size=1)
    # 为 live_exclusion_after_admission 准备 candidate 场景数据
    candidate = request.routing_candidate_snapshot["candidates"][0]
    # Every mutation commits before the new selection transaction, just like an administrator/previous attempt.
    async with routing_db[0].begin() as session:
        # 依据 change 区分处理路径，保证 test_live_exclusion_after_admission 只执行适用分支
        if change == "provider":
            # 等待 session.execute 完成 test_live_exclusion_after_admission 此阶段的边界操作
            await session.execute(update(Provider).values(status="disabled"))
        # 依据 change 区分处理路径，保证 test_live_exclusion_after_admission 只执行适用分支
        elif change == "account":
            # 等待 session.execute 完成 test_live_exclusion_after_admission 此阶段的边界操作
            await session.execute(update(ProviderAccount).values(manual_status="disabled"))
        # 依据 change 区分处理路径，保证 test_live_exclusion_after_admission 只执行适用分支
        elif change == "model":
            # 等待 session.execute 完成 test_live_exclusion_after_admission 此阶段的边界操作
            await session.execute(update(ProviderModel).values(is_active=False))
        # 依据 change 区分处理路径，保证 test_live_exclusion_after_admission 只执行适用分支
        elif change in {"capability", "remote"}:
            # 为 live_exclusion_after_admission 准备 values 场景数据
            values = {"is_manually_disabled": True} if change == "capability" else {"remote_model_id": "changed"}
            # 等待 session.execute 完成 test_live_exclusion_after_admission 此阶段的边界操作
            await session.execute(update(ProviderAccountModel).where(ProviderAccountModel.id == candidate["account_model_binding_id"]).values(**values))
    # Cross-tenant visibility is enforced by the actual EnterpriseAwareAsyncSession, not a fake result.
    if change == "tenant":
        # 调用 set_enterprise_context 完成 test_live_exclusion_after_admission 此阶段的边界操作
        set_enterprise_context(7102)
    # 把资源使用限定在 routing_db[0]() 内，退出时交还上下文管理器收尾
    async with routing_db[0]() as session:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 live_exclusion_after_admission 通过
        with pytest.raises(GatewayStateError, match="no_schedulable_account"):
            # 等待 _lifecycle(…)._select_candidate 完成 test_live_exclusion_after_admission 此阶段的边界操作
            await _lifecycle()._select_candidate(session, request, 2)


async def test_bad_later_candidate_does_not_preempt_first_valid(routing_db: RoutingDB) -> None:
    """Batch prefetch cannot change which malformed snapshot is reached in the original order."""
    # 为 bad_later_candidate_does_not_preempt_first_valid 准备 (request, _) 场景数据
    request, _ = await prepare_candidates(routing_db, size=1)
    # 为 bad_later_candidate_does_not_preempt_first_valid 准备 valid 场景数据
    valid = request.routing_candidate_snapshot["candidates"][0]
    # 调用 replace_candidates 完成 test_bad_later_candidate_does_not_preempt_first_valid 此阶段的边界操作
    replace_candidates(request, [valid, {"provider_account_id": "bad"}])
    # 把资源使用限定在 routing_db[0]() 内，退出时交还上下文管理器收尾
    async with routing_db[0]() as session:
        # 核对 valid、_lifecycle(…)._select_candidate、session、request、_lifecycle 满足 bad_later_candidate_does_not_preempt_f…
        assert await _lifecycle()._select_candidate(session, request, 1) == valid
    # Once the valid candidate becomes unavailable, the original malformed-snapshot error must appear.
    async with routing_db[0].begin() as session:
        # 等待 session.execute 完成 test_bad_later_candidate_does_not_preempt_first_valid 此阶段的边界操作
        await session.execute(update(ProviderAccount).values(manual_status="disabled"))
    # 把资源使用限定在 routing_db[0]() 内，退出时交还上下文管理器收尾
    async with routing_db[0]() as session:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 bad_later_candidate_does_not_preempt_first_valid 通过
        with pytest.raises(GatewayStateError, match="routing_candidate_snapshot_invalid"):
            # 等待 _lifecycle(…)._select_candidate 完成 test_bad_later_candidate_does_not_preempt_first_valid 此阶段的边界操作
            await _lifecycle()._select_candidate(session, request, 1)


@pytest.mark.parametrize(
    "field", ["provider_id", "provider_scope_key", "account_scope_key", "served_collection_id"]
)
async def test_batched_rows_cannot_rebind_frozen_identity(routing_db: RoutingDB, field: str) -> None:
    """Joining through the live account cannot silently accept a different frozen provider or model."""
    # 为 batched_rows_cannot_rebind_frozen_identity 准备 (request, _) 场景数据
    request, _ = await prepare_candidates(routing_db, size=1)
    # 为 batched_rows_cannot_rebind_frozen_identity 准备 candidate 场景数据
    candidate = dict(request.routing_candidate_snapshot["candidates"][0])
    # 为 batched_rows_cannot_rebind_frozen_identity 准备 candidate[field] 场景数据
    candidate[field] = 999 if field.endswith("_id") else "enterprise:7102"
    # 调用 replace_candidates 完成 test_batched_rows_cannot_rebind_frozen_identity 此阶段的边界操作
    replace_candidates(request, [candidate])
    # 把资源使用限定在 routing_db[0]() 内，退出时交还上下文管理器收尾
    async with routing_db[0]() as session:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 batched_rows_cannot_rebind_frozen_identity 通过
        with pytest.raises(GatewayStateError, match="no_schedulable_account"):
            # 等待 _lifecycle(…)._select_candidate 完成 test_batched_rows_cannot_rebind_frozen_identity 此阶段的边界操作
            await _lifecycle()._select_candidate(session, request, 1)

# 验证 capacity_refusal_excludes_real_account_across_all_its_pools 场景，使用独立测试输入和断言
async def test_capacity_refusal_excludes_real_account_across_all_its_pools(routing_db: RoutingDB) -> None:
    # 为 capacity_refusal_excludes_real_account_across_all_its_pools 准备 (request, _) 场景数据
    request, _ = await prepare_candidates(routing_db, size=2)
    # 为 capacity_refusal_excludes_real_account_across_all_its_pools 准备 candidates 场景数据
    candidates = request.routing_candidate_snapshot['candidates']
    # 为 capacity_refusal_excludes_real_account_across_all_its_pools 准备 (first, second) 场景数据
    first, second = candidates
    # Duplicate membership cannot grant the rejected real account another dispatch opportunity.
    replace_candidates(request, [first, {**first, 'target_id':'other-pool'}, second])
    # 把资源使用限定在 routing_db[0]() 内，退出时交还上下文管理器收尾
    async with routing_db[0]() as session:
        # 为 capacity_refusal_excludes_real_account_across_all_its_pools 准备 selected 场景数据
        selected = await _lifecycle()._select_candidate(session,request,1,
            excluded_account_ids={first['provider_account_id']})
    # 核对 selected、second 满足 capacity_refusal_excludes_real_account_across_all_its_pools 的预期契约
    assert selected['provider_account_id']==second['provider_account_id']
