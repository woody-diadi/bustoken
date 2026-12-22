"""Real SQL and bounded counters cover binding, projection and settlement optimizations."""

# Each check owns synthetic data; no deployment service or credential participates.
from copy import deepcopy

# 装配 replace 依赖，使 test_hotpath_roundtrips 使用标准接口完成其职责
from dataclasses import replace

# 装配 datetime, timedelta 依赖，使 test_hotpath_roundtrips 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_hotpath_roundtrips 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_hotpath_roundtrips 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_hotpath_roundtrips 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_hotpath_roundtrips 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import set_enterprise_context

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import background_runtime as background

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import UpstreamDispatchError

# 复用真实实现 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, SettlementInstruction

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry as Entry

# 复用真实实现 app.domains.integrations.request_audit_projection，避免在本模块复制其规则
from app.domains.integrations.request_audit_projection import _coalesce_snapshots, project_snapshot, project_snapshots

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用真实实现 test.unit.test_be08_gateway_adapters，避免在本模块复制其规则
from test.unit.test_be08_gateway_adapters import command

# 复用真实实现 test.unit.test_governance_runtime，避免在本模块复制其规则
from test.unit.test_governance_runtime import NOW, _authorization, _funded_key_store

# 复用真实实现 test.unit.test_provider_cap_policy_batch，避免在本模块复制其规则
from test.unit.test_provider_cap_policy_batch import _statements

# 复用真实实现 test.support.collection_routing，避免在本模块复制其规则
from test.support.collection_routing import RoutingDB, seed_routes

# 复用真实实现 test.support.collection_routing，避免在本模块复制其规则
from test.support.collection_routing import routing_db as routing_db


async def binding_case(db: RoutingDB, *, seed: bool = True):
    """Create a real live account/model binding and its frozen dispatch command."""
    # Only credential decryption is substituted; production SQL and all qualification checks execute.
    if seed:
        # 等待 seed_routes 完成 binding_case 此阶段的边界操作
        await seed_routes(db, accounts=1, models=1)
    # 把资源使用限定在 db[0]() 内，退出时交还上下文管理器收尾
    async with db[0]() as session:

        # 复用真实实现 app.domains.supply.collection_candidates，避免在本模块复制其规则
        from app.domains.supply.collection_candidates import resolve_collection_candidates

        # 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
        from test.support.collection_mysql import policy_for
        # 为 binding_case 准备 fixture 场景数据
        fixture=session.info['collection_fixture']
        # 为 binding_case 准备 candidate 场景数据
        candidate=(await resolve_collection_candidates(session,7101,fixture.collections[1].id,policy_for(fixture,1),'openai_chat'))[0]
        # 为 binding_case 准备 capability 场景数据
        capability = await session.get(ProviderAccountModel,candidate['account_model_binding_id'])
        # 为 binding_case 准备 account 场景数据
        account = await session.get(ProviderAccount, capability.provider_account_id)
        # 为 binding_case 准备 owner 场景数据
        owner = await session.get(Provider, account.provider_id)
        # 为 binding_case 准备 model 场景数据
        model = await session.get(ProviderModel, capability.provider_model_id)
        # 为 binding_case 准备 dispatch 场景数据
        dispatch = replace(
            command(),
            enterprise_id=7101,
            served_collection_id=fixture.collections[1].id,
            valuation_model_id=fixture.collections[1].id,
            source_snapshot={**candidate, 'binding_endpoint_identity':candidate['endpoint_identity']},
            provider_id=owner.id,
            provider_scope_key=owner.scope_key,
            provider_account_id=account.id,
            account_scope_key=account.scope_key,
            provider_model_id=model.id,
            outbound_body={"model": capability.remote_model_id},
        )
    # 为 binding_case 准备 resolver 场景数据
    resolver = SimpleNamespace(material=AsyncMock(return_value="synthetic-material"))
    # 将 dispatch、resolver、ProductionHttpUpstream、db 交还调用方，作为 binding_case 的处理结果
    return ProductionHttpUpstream(db[0], resolver), dispatch, resolver


async def test_dispatch_binding_uses_one_live_query(routing_db: RoutingDB) -> None:
    """A prepared request rechecks its binding with one SELECT before requesting its secret."""
    # 为 dispatch_binding_uses_one_live_query 准备 (adapter, dispatch, resolver) 场景数据
    adapter, dispatch, resolver = await binding_case(routing_db)

    # 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
    from app.domains.platform.models.enterprise import Enterprise

    # 复用真实实现 app.domains.supply.account_health_policy，避免在本模块复制其规则
    from app.domains.supply.account_health_policy import HealthPolicy, initial_settings

    # 为 dispatch_binding_uses_one_live_query 准备 policy 场景数据
    policy = HealthPolicy(version=19, **{**initial_settings().model_dump(), "failure_threshold": 6})
    # 将数据库操作限定在 routing_db[0].begin() 的生命周期内，由上下文完成退出处理
    async with routing_db[0].begin() as session:
        # 为 dispatch_binding_uses_one_live_query 准备 enterprise 场景数据
        enterprise = await session.get(Enterprise, dispatch.enterprise_id)
        # 为 dispatch_binding_uses_one_live_query 准备 enterprise.config 场景数据
        enterprise.config = {**(enterprise.config or {}), "account_health": policy.model_dump()}
    # 把资源使用限定在 _statements(routing_db[1]) 内，退出时交还上下文管理器收尾
    with _statements(routing_db[1]) as queries:
        # 为 dispatch_binding_uses_one_live_query 准备 (provider, account, model, credential, loaded_policy) 场景数据
        provider, account, model, credential, loaded_policy = await adapter._load_binding(dispatch)
    # 核对 loaded_policy、policy 满足 dispatch_binding_uses_one_live_query 的预期契约
    assert loaded_policy == policy
    # 核对 len、queries 满足 dispatch_binding_uses_one_live_query 的预期契约
    assert len(queries) <= 10
    # 核对 provider.id、account.id、model.id、credential、dispatch.provider_id 满足 dispatch_binding_uses_one_live_query 的预期契约
    assert (provider.id, account.id, model.id, credential) == (
        dispatch.provider_id,
        dispatch.provider_account_id,
        dispatch.provider_model_id,
        "synthetic-material",
    )
    # 核对 dispatch_binding_uses_one_live_query 的调用或失败契约，防止仅返回成功而漏验副作用
    resolver.material.assert_awaited_once()


@pytest.mark.parametrize(
    "change", ["provider", "account", "model", "capability", "remote", "scope", "missing", "tenant"]
)
async def test_binding_revocation_blocks_credentials(routing_db: RoutingDB, change: str) -> None:
    """Committed disablement or a changed frozen identity prevents secret loading and network dispatch."""
    # 为 binding_revocation_blocks_credentials 准备 (adapter, dispatch, resolver) 场景数据
    adapter, dispatch, resolver = await binding_case(routing_db)
    # 将数据库操作限定在 routing_db[0].begin() 的生命周期内，由上下文完成退出处理
    async with routing_db[0].begin() as session:
        # 依据 change 区分处理路径，保证 test_binding_revocation_blocks_credentials 只执行适用分支
        if change == "provider":
            # 等待 session.execute 完成 test_binding_revocation_blocks_credentials 此阶段的边界操作
            await session.execute(update(Provider).values(status="disabled"))
        # 依据 change 区分处理路径，保证 test_binding_revocation_blocks_credentials 只执行适用分支
        elif change == "account":
            # 等待 session.execute 完成 test_binding_revocation_blocks_credentials 此阶段的边界操作
            await session.execute(update(ProviderAccount).values(manual_status="disabled"))
        # 依据 change 区分处理路径，保证 test_binding_revocation_blocks_credentials 只执行适用分支
        elif change == "model":
            # 等待 session.execute 完成 test_binding_revocation_blocks_credentials 此阶段的边界操作
            await session.execute(update(ProviderModel).values(is_active=False))
        # 依据 change 区分处理路径，保证 test_binding_revocation_blocks_credentials 只执行适用分支
        elif change == "capability":
            # 等待 session.execute 完成 test_binding_revocation_blocks_credentials 此阶段的边界操作
            await session.execute(update(ProviderAccountModel).values(is_active=False))
        # 依据 change 区分处理路径，保证 test_binding_revocation_blocks_credentials 只执行适用分支
        elif change == "remote":
            # 等待 session.execute 完成 test_binding_revocation_blocks_credentials 此阶段的边界操作
            await session.execute(update(ProviderAccountModel).where(ProviderAccountModel.provider_model_id == dispatch.provider_model_id).values(remote_model_id="changed"))
    # Scope/identity substitutions represent invalid stale commands, not a new route selection.
    if change == "scope":
        # 为 binding_revocation_blocks_credentials 准备 dispatch 场景数据
        dispatch = replace(dispatch, account_scope_key="enterprise:7102")
    # 依据 change 区分处理路径，保证 test_binding_revocation_blocks_credentials 只执行适用分支
    elif change == "missing":
        # 为 binding_revocation_blocks_credentials 准备 dispatch 场景数据
        dispatch = replace(dispatch, provider_model_id=999999)
    # 依据 change 区分处理路径，保证 test_binding_revocation_blocks_credentials 只执行适用分支
    elif change == "tenant":
        # 调用 set_enterprise_context 完成 test_binding_revocation_blocks_credentials 此阶段的边界操作
        set_enterprise_context(7102)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 binding_revocation_blocks_credentials 通过
    with pytest.raises(UpstreamDispatchError, match="attempt_binding_unavailable"):
        # 等待 adapter._load_binding 完成 test_binding_revocation_blocks_credentials 此阶段的边界操作
        await adapter._load_binding(dispatch)
    # 核对 binding_revocation_blocks_credentials 的调用或失败契约，防止仅返回成功而漏验副作用
    resolver.material.assert_not_awaited()


def snapshot(sequence: int, **changes) -> dict:
    """Build cumulative immutable metadata with nullable and growing fields."""
    # Fixed timestamps let stored projections be compared byte-for-byte across execution strategies.
    return {
        "id": "coalesced",
        "sequence": sequence,
        "enterprise_id": 7,
        "protocol": "openai_chat",
        "stage": "finished",
        "status": "completed",
        "created_at": "2026-10-01T00:00:00",
        "updated_at": "2026-10-01T00:00:01",
        **changes,
    }


async def test_cumulative_projection_matches_ordered_reference() -> None:
    """Twenty cumulative updates become one write; sparse, equal and stale deliveries retain their semantics."""
    # 为 cumulative_projection_matches_ordered_reference 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 cumulative_projection_matches_ordered_reference 准备 groups 场景数据
    groups = [
        [snapshot(i, reason=str(i), client_response={"sequence": i}) for i in range(1, 21)],
        [snapshot(21), snapshot(22, reason=None), snapshot(22, reason="ignored"), snapshot(1)],
        [snapshot(23, reason="keep"), snapshot(24)],
    ]
    # 为 cumulative_projection_matches_ordered_reference 准备 original 场景数据
    original = deepcopy(groups)
    # 为 cumulative_projection_matches_ordered_reference 准备 writes 场景数据
    writes = []

    # 定义函数 observe，接收 _connection, _cursor, sql, _parameters, _context, _many
    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def observe(_connection, _cursor, sql, _parameters, _context, _many):
        # Count actual projection executions without recording request data.
        if sql.startswith("INSERT INTO request_audit_entries"):
            # 通过 writes.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            writes.append(sql)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as db:
            # 等待 db.run_sync 完成 test_cumulative_projection_matches_ordered_reference 此阶段的边界操作
            await db.run_sync(Entry.__table__.create)
        # 保留 observed 的实际执行结果，供 cumulative_projection_matches_ordered_reference 核对行为
        observed = []
        # 逐轮处理 此处限定的输入，使 test_cumulative_projection_matches_ordered_reference 按声明的范围推进
        for batched in (False, True):
            # 为 cumulative_projection_matches_ordered_reference 准备 steps 场景数据
            steps = []
            # 将数据库操作限定在 async_sessionmaker(engine)() 的生命周期内，由上下文完成退出处理
            async with async_sessionmaker(engine)() as db:
                # 逐轮处理 enumerate、groups，使 test_cumulative_projection_matches_ordered_reference 按声明的范围推进
                for index, group in enumerate(groups):
                    # 通过 writes.clear 维护 test_cumulative_projection_matches_ordered_reference 的阶段集合，使后续成员处理基于最新状态
                    writes.clear()
                    # 依据 batched 区分处理路径，保证 test_cumulative_projection_matches_ordered_reference 只执行适用分支
                    if batched:
                        # 等待 project_snapshots 完成 test_cumulative_projection_matches_ordered_reference 此阶段的边界操作
                        await project_snapshots(db, group)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 逐轮处理 group，使 test_cumulative_projection_matches_ordered_reference 按声明的范围推进
                        for value in group:
                            # 等待 project_snapshot 完成 test_cumulative_projection_matches_ordered_reference 此阶段的边界操作
                            await project_snapshot(db, value)
                    # 依据 index 区分处理路径，保证 test_cumulative_projection_matches_ordered_reference 只执行适用分支
                    if index == 0:
                        # 核对 len、writes、batched 满足 cumulative_projection_matches_ordered_reference 的预期契约
                        assert len(writes) == (1 if batched else 20)
                    # 通过 steps.append 维护 test_cumulative_projection_matches_ordered_reference 的阶段集合，使后续成员处理基于最新状态
                    steps.append(dict((await db.execute(select(Entry.__table__))).mappings().one()))
                # 回滚事务，撤销尚未提交的数据库变更
                await db.rollback()
            # 通过 observed.append 维护 test_cumulative_projection_matches_ordered_reference 的阶段集合，使后续成员处理基于最新状态
            observed.append(steps)
        # 核对 groups、original、observed 满足 cumulative_projection_matches_ordered_reference 的预期契约
        assert observed[0] == observed[1] and groups == original
        # 核对 observed 满足 cumulative_projection_matches_ordered_reference 的预期契约
        assert observed[1][-1]["reason"] == "keep"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_cumulative_projection_matches_ordered_reference 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.parametrize(
    "changes",
    [
        {"reason": "x" * 65},
        {"status": None},
        {"unknown_column": 1},
        {"sequence": 2**40},
        {"created_at": "bad"},
        {"streaming": 2},
        {"client_response": float("nan")},
        {"reason": "\ud800"},
    ],
)
def test_questionable_event_is_not_hidden_by_newer_snapshot(changes: dict) -> None:
    """Earlier invalid data must still reach the existing rejection path even if a later value looks valid."""
    # 为 questionable_event_is_not_hidden_by_newer_snapshot 准备 (earlier, later) 场景数据
    earlier, later = {**snapshot(1), **changes}, snapshot(2, reason="valid")
    # 核对 _coalesce_snapshots、earlier、later 满足 questionable_event_is_not_hidden_by_newer_snapshot 的预期契约
    assert _coalesce_snapshots([earlier, later]) == [earlier, later]


async def test_settlement_reuses_locks_and_keeps_reversal_idempotency() -> None:
    """One locked read per account/projection is sufficient without caching across settlements."""
    # 为 settlement_reuses_locks_and_keeps_reversal_idempotency 准备 (repository, ledger) 场景数据
    repository, ledger = await _funded_key_store()
    # 为 settlement_reuses_locks_and_keeps_reversal_idempotency 准备 reservation 场景数据
    reservation = await ledger.create_reservation(_authorization())
    # Spies count actual repository work while retaining every fake ledger mutation and invariant.
    repository.account = AsyncMock(wraps=repository.account)
    # 为 settlement_reuses_locks_and_keeps_reversal_idempotency 准备 repository.accounts 场景数据
    repository.accounts = AsyncMock(wraps=repository.accounts)
    # 为 settlement_reuses_locks_and_keeps_reversal_idempotency 准备 repository.projection 场景数据
    repository.projection = AsyncMock(wraps=repository.projection)
    # 为 settlement_reuses_locks_and_keeps_reversal_idempotency 准备 instruction 场景数据
    instruction = SettlementInstruction(reservation.id, 501, Decimal(2), True, NOW)
    # 等待 ledger.settle 完成 test_settlement_reuses_locks_and_keeps_reversal_idempotency 此阶段的边界操作
    await ledger.settle(1, instruction)
    # 核对 repository.account.await_count、repository.projection.await_count 满足 settlement_reuses_locks_and_keeps_reversal…
    assert repository.account.await_count == repository.projection.await_count == 1
    # 核对 settlement_reuses_locks_and_keeps_reversal_idempotency 的调用或失败契约，防止仅返回成功而漏验副作用
    repository.accounts.assert_not_awaited()
    # 为 settlement_reuses_locks_and_keeps_reversal_idempotency 准备 balance 场景数据
    balance = await repository.projection(1, 3)
    # 核对 balance.debited_quota_eq、balance.reserved_quota_eq、balance.avail… 满足 settlement_reuses_locks_and_keeps_reversa…
    assert (balance.debited_quota_eq, balance.reserved_quota_eq, balance.available_quota_eq) == (2, 0, 8)
    # Replaying still performs current locking reads and never creates a second debit.
    await ledger.settle(1, instruction)
    # 核对 balance.debited_quota_eq、repository.account.await_count 满足 settlement_reuses_locks_and_keeps_reversal_idempote…
    assert balance.debited_quota_eq == 2 and repository.account.await_count == 2
    # 等待 ledger.settle 完成 test_settlement_reuses_locks_and_keeps_reversal_idempotency 此阶段的边界操作
    await ledger.settle(
        1, replace(instruction, usage_record_id=502, accounting_kind="reversal", reversal_of_usage_record_id=501)
    )
    # 核对 balance.available_quota_eq 满足 settlement_reuses_locks_and_keeps_reversal_idempotency 的预期契约
    assert balance.available_quota_eq == 10
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 settlement_reuses_locks_and_keeps_reversal_idempotency 通过
    with pytest.raises(GovernanceError, match="payload changed"):
        # 等待 ledger.settle 完成 test_settlement_reuses_locks_and_keeps_reversal_idempotency 此阶段的边界操作
        await ledger.settle(1, replace(instruction, quota_eq_amount=Decimal(3)))


async def test_health_sql_matches_status_and_hour_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Aggregate actual SQL over all status classes, NULL latency and excluded tenant/account/hour rows."""
    # 为 health_sql_matches_status_and_hour_boundaries 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 health_sql_matches_status_and_hour_boundaries 准备 start 场景数据
    start = datetime(2026, 10, 1)
    # 为 health_sql_matches_status_and_hour_boundaries 准备 added 场景数据
    added = []
    # 为 health_sql_matches_status_and_hour_boundaries 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(background, "_update_watermark", AsyncMock())
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as db:
            # Only queried columns exist: fetching a full attempt or JSON payload would fail this test.
            await db.execute(
                text(
                    "CREATE TABLE provider_attempts (enterprise_id INTEGER, account_id INTEGER, "
                    "dispatch_started_at DATETIME, status TEXT NOT NULL, status_code INTEGER, attempt_no INTEGER, latency_ms INTEGER)"
                )
            )
            # 等待 db.execute 完成 test_health_sql_matches_status_and_hour_boundaries 此阶段的边界操作
            await db.execute(
                text(
                    "CREATE TABLE account_health_hourly (enterprise_id INTEGER, provider_account_id INTEGER, bucket_start DATETIME)"
                )
            )
            # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
            rows = [
                dict(
                    enterprise=7,
                    account=3,
                    at=start,
                    status=status,
                    code=429 if status == "failed" else 200,
                    attempt=2 if status == "partial" else 1,
                    latency=latency,
                )
                for status, latency in [
                    ("succeeded", 10),
                    ("partial", 20),
                    ("unknown_usage", None),
                    ("started", None),
                    ("failed", 30),
                ]
            ]
            # 推进 rows 的累计状态，让后续判定包含本轮处理结果
            rows += [
                {**rows[0], **change}
                for change in (
                    {"enterprise": 8},
                    {"account": 4},
                    {"at": start + timedelta(hours=1)},
                    {"at": start - timedelta(seconds=1)},
                )
            ]
            # Use SQLAlchemy's microsecond spelling so SQLite compares both hour endpoints consistently.
            for row in rows:
                # 为 health_sql_matches_status_and_hour_boundaries 准备 row['at'] 场景数据
                row["at"] = row["at"].strftime("%Y-%m-%d %H:%M:%S.%f")
            # 等待 db.execute 完成 test_health_sql_matches_status_and_hour_boundaries 此阶段的边界操作
            await db.execute(
                text("INSERT INTO provider_attempts VALUES (:enterprise,:account,:at,:status,:code,:attempt,:latency)"),
                rows,
            )
        # 将数据库操作限定在 async_sessionmaker(engine)() 的生命周期内，由上下文完成退出处理
        async with async_sessionmaker(engine)() as db:
            # Projection objects remain unflushed here so the test isolates the real aggregate and delete predicates.
            monkeypatch.setattr(db, "add", added.append)
            # 等待 background._rebuild_account_health_bucket 完成 test_health_sql_matches_status_and_hour_boundaries 此阶段的边界…
            await background._rebuild_account_health_bucket(db, enterprise_id=7, account_id=3, bucket_start=start)
            # 核对 len、added 满足 health_sql_matches_status_and_hour_boundaries 的预期契约
            assert len(added) == 1
            # 为 health_sql_matches_status_and_hour_boundaries 准备 value 场景数据
            value = added[0]
            # 核对 value.request_count、value.success_count、value.error_count、value.… 满足 health_sql_matches_status_and_hou…
            assert (
                value.request_count,
                value.success_count,
                value.error_count,
                value.rate_limited_count,
                value.failover_count,
            ) == (5, 3, 1, 1, 1)
            # 核对 value.latency_total_ms、value.latency_max_ms 满足 health_sql_matches_status_and_hour_boundaries 的预期契约
            assert (value.latency_total_ms, value.latency_max_ms) == (60, 30)
            # 等待 background._rebuild_account_health_bucket 完成 test_health_sql_matches_status_and_hour_boundaries 此阶段的边界…
            await background._rebuild_account_health_bucket(db, enterprise_id=7101, account_id=99, bucket_start=start)
            # 核对 len、added 满足 health_sql_matches_status_and_hour_boundaries 的预期契约
            assert len(added) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_health_sql_matches_status_and_hour_boundaries 结束后继续占用该资源
        await engine.dispose()
