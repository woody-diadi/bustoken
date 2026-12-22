"""Independent collection charges and procurement states on immutable MySQL facts."""

# 装配 UTC, datetime, timedelta 依赖，使 test_collection_cost_states_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_collection_cost_states_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_collection_cost_states_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid 依赖，使 test_collection_cost_states_mysql 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_collection_cost_states_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.costing.background，避免在本模块复制其规则
from app.domains.costing.background import UsageValuedCostingConsumer

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    ProviderAccountCostRateLine,
    ProviderAccountCostVersion,
    UsageCostEntry,
    UsageCostProjection,
)

# 复用真实实现 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import SqlAlchemyCostingUnitOfWorkFactory

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema

# 复用真实实现 test.unit.test_costing_background，避免在本模块复制其规则
from test.unit.test_costing_background import _payload


# 为 collection_cost_states_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 定义异步函数 consume_usage，接收 sessions, usage
async def consume_usage(sessions, usage):
    # 为 consume_usage 准备 payload 场景数据
    payload = {
        **_payload(usage_id=usage.id),
        "request_id": usage.request_id,
        "provider_attempt_id": usage.provider_attempt_id,
        "provider_account_id": usage.provider_account_id,
        "quota_eq_amount": str(usage.quota_eq_amount),
        "normalized_quantity_snapshot": usage.normalized_quantity_snapshot,
        "accounted_at": usage.accounted_at.isoformat(),
    }
    # 将 UsageValuedCostingConsumer(…).consume、payload、UsageVa… 交还调用方，作为 consume_usage 的处理结果
    return await UsageValuedCostingConsumer(SqlAlchemyCostingUnitOfWorkFactory(sessions)).consume(
        event_id=f"collection-cost-{usage.id}", payload_hash="a" * 64, payload=payload
    )


# 验证 collection_internal_price_does_not_select_procurement_cost 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "internal,procurement,expected", [("0", "2", "valued"), ("7", "0", "valued"), ("7", None, "pending")]
)
async def test_collection_internal_price_does_not_select_procurement_cost(
    settlement_schema, internal, procurement, expected
):
    # 为 collection_internal_price_does_not_select_procurement_cost 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 collection_internal_price_does_not_select_procurement_cost 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 template 场景数据
            template = await db.get(ProviderAccountCostVersion, 6001)
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 version 场景数据
            version = clone(
                template,
                version_no=900 + int(internal) + (1 if procurement is None else 0),
                pricing_strategy="statement_only" if procurement is None else "dimension_rates",
                status="active",
                settlement_currency="CNY",
                minimum_charge=Decimal(0),
            )
            # 通过 db.add 维护 test_collection_internal_price_does_not_select_procurement_cost 的阶段集合，使后续成员处理基于最新状态
            db.add(version)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 source_usage 场景数据
            source_usage = await db.get(UsageRecord, 7401)
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 source_attempt 场景数据
            source_attempt = await db.get(ProviderAttempt, source_usage.provider_attempt_id)
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 source_request 场景数据
            source_request = await db.scalar(
                select(GatewayRequest).where(GatewayRequest.request_id == source_usage.request_id)
            )
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 key 场景数据
            key = "independent-cost-" + uuid.uuid4().hex
            # 通过 db.add 维护 test_collection_internal_price_does_not_select_procurement_cost 的阶段集合，使后续成员处理基于最新状态
            db.add(clone(source_request, request_id=key, client_idempotency_key=key))
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 attempt 场景数据
            attempt = clone(source_attempt, request_id=key, cost_version_id_at_dispatch=version.id)
            # 通过 db.add 维护 test_collection_internal_price_does_not_select_procurement_cost 的阶段集合，使后续成员处理基于最新状态
            db.add(attempt)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 usage 场景数据
            usage = clone(
                source_usage,
                request_id=key,
                provider_attempt_id=attempt.id,
                fact_key=key,
                fact_payload_hash=uuid.uuid4().hex * 2,
                quota_eq_amount=Decimal(internal),
            )
            # 通过 db.add 维护 test_collection_internal_price_does_not_select_procurement_cost 的阶段集合，使后续成员处理基于最新状态
            db.add(usage)
            # 依据 procurement 区分处理路径，保证 test_collection_internal_price_does_not_select_procurement_cost 只执行适用分支
            if procurement is not None:
                # Explicit contract prices every token dimension, including exact zeros.
                for dimension in (
                    "input_tokens",
                    "output_tokens",
                    "cache_read_tokens",
                    "cache_creation_tokens",
                    "reasoning_tokens",
                ):
                    # 通过 db.add 维护 test_collection_internal_price_does_not_select_procurement_cost 的阶段集合，使后续成员处理基于最新状态
                    db.add(
                        ProviderAccountCostRateLine(
                            enterprise_id=1,
                            cost_version_id=version.id,
                            provider_model_id=attempt.provider_model_id,
                            service_tier="default",
                            usage_dimension=dimension,
                            quantity_unit="token",
                            unit_size=Decimal(1),
                            settlement_unit_rate=Decimal(procurement),
                        )
                    )
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # 为 collection_internal_price_does_not_select_procurement_cost 准备 first 场景数据
        first = await consume_usage(sessions, usage)
        # 核对 first.status、expected 满足 collection_internal_price_does_not_select_procurement_cost 的预期契约
        assert first.status == expected
        # 为 collection_internal_price_does_not_select_procurement_cost 准备 replay 场景数据
        replay = await consume_usage(sessions, usage)
        # 核对 replay.status、expected 满足 collection_internal_price_does_not_select_procurement_cost 的预期契约
        assert replay.status == expected
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 entries 场景数据
            entries = list(await db.scalars(select(UsageCostEntry).where(UsageCostEntry.usage_record_id == usage.id)))
            # 为 collection_internal_price_does_not_select_procurement_cost 准备 projection 场景数据
            projection = await db.scalar(
                select(UsageCostProjection).where(UsageCostProjection.usage_record_id == usage.id)
            )
            # 核对 projection.costing_status、expected 满足 collection_internal_price_does_not_select_procurement_cost 的预期契约
            assert projection.costing_status == expected
            # 核对 Await.quota_eq_amount、Decimal、internal、db.get、UsageRecord 满足 collection_internal_price_does_not_select…
            assert (await db.get(UsageRecord, usage.id)).quota_eq_amount == Decimal(internal)
            # 依据 procurement 区分处理路径，保证 test_collection_internal_price_does_not_select_procurement_cost 只执行适用分支
            if procurement is None:
                # 核对 first.failure_code 满足 collection_internal_price_does_not_select_procurement_cost 的预期契约
                assert first.failure_code == "provider_statement_pending"
                assert entries == []  # Missing bill is never a fabricated zero-cost ledger entry.
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 核对 first.entry_id、replay.entry_id、len、entries 满足 collection_internal_price_does_not_select_procuremen…
                assert len(entries) == 1 and first.entry_id == replay.entry_id
                # 核对 entries[索引].cost_version_id、version.id、entries 满足 collection_internal_price_does_not_select_procur…
                assert entries[0].cost_version_id == version.id
                # 依据 procurement 区分处理路径，保证 test_collection_internal_price_does_not_select_procurement_cost 只执行适用分支
                if procurement == "0":
                    # 核对 entries[索引].settlement_amount、Decimal、entries 满足 collection_internal_price_does_not_select_pro…
                    assert entries[0].settlement_amount == Decimal(0)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 为 collection_internal_price_does_not_select_procurement_cost 准备 billable 场景数据
                    billable = sum(
                        Decimal(str(usage.normalized_quantity_snapshot.get(name, 0)))
                        for name in (
                            "input_tokens",
                            "output_tokens",
                            "cache_read_tokens",
                            "cache_creation_tokens",
                            "reasoning_tokens",
                        )
                    )
                    # 核对 entries[索引].settlement_amount、billable、entries、Decimal、procureme… 满足 collection_internal_price…
                    assert entries[0].settlement_amount == billable * Decimal(procurement) > 0
                    # 核对 entries[索引].settlement_amount、Decimal、internal、entries 满足 collection_internal_price_does_not_s…
                    assert entries[0].settlement_amount != Decimal(internal)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_collection_internal_price_does_not_select_procurement_cost 结束后继续占用该资源
        await engine.dispose()


# 验证 unknown_usage_retains_liability_without_zero_usage_or_cost 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_unknown_usage_retains_liability_without_zero_usage_or_cost(settlement_schema):

    # 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
    from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle, attempt_state_from_model

    # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 at 捕获时间基准，后续时间比较复用这一时点
    at = datetime.now(UTC)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 usage 场景数据
            usage = await db.get(UsageRecord, 7401)
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 original_attempt 场景数据
            original_attempt = await db.get(ProviderAttempt, usage.provider_attempt_id)
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 original_request 场景数据
            original_request = await db.scalar(
                select(GatewayRequest).where(GatewayRequest.request_id == usage.request_id)
            )
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 original_reservation 场景数据
            original_reservation = await db.get(QuotaReservation, usage.quota_reservation_id)
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 key 场景数据
            key = "unknown-cost-" + uuid.uuid4().hex
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 candidates 场景数据
            candidates = [
                {
                    "provider_id": original_attempt.provider_id,
                    "provider_account_id": original_attempt.account_id,
                    "provider_model_id": original_attempt.provider_model_id,
                    "served_collection_id": original_attempt.served_collection_id,
                }
            ]
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 request 场景数据
            request = clone(
                original_request,
                request_id=key,
                client_idempotency_key=key,
                status="upstream_running",
                routing_candidate_snapshot={
                    "candidates": candidates,
                    "candidate_checksum": canonical_digest(candidates),
                },
                scope_snapshot={
                    field: getattr(original_request, field)
                    for field in (
                        "accounting_scope",
                        "user_id",
                        "user_primary_department_id",
                        "access_key_id",
                        "department_id",
                        "project_id",
                        "project_department_allocation_id",
                    )
                },
            )
            # 通过 db.add 维护 test_unknown_usage_retains_liability_without_zero_usage_or_cost 的阶段集合，使后续成员处理基于最新状态
            db.add(request)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 reservation 场景数据
            reservation = clone(
                original_reservation,
                request_id=key,
                status="active",
                settled_quota_eq=Decimal(0),
                released_unused_quota_eq=Decimal(0),
                overrun_quota_eq=Decimal(0),
                remaining_reserved_quota_eq=original_reservation.authorized_quota_eq,
            )
            # 通过 db.add 维护 test_unknown_usage_retains_liability_without_zero_usage_or_cost 的阶段集合，使后续成员处理基于最新状态
            db.add(reservation)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 attempt 场景数据
            attempt = clone(
                original_attempt,
                request_id=key,
                status="dispatching",
                raw_usage_snapshot=None,
                may_have_consumed=True,
                terminal_at=None,
            )
            # 通过 db.add 维护 test_unknown_usage_retains_liability_without_zero_usage_or_cost 的阶段集合，使后续成员处理基于最新状态
            db.add(attempt)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
        # No external lease exists in this fixture, so the production transition needs no Redis I/O.
        lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=None)
        # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 request_state 场景数据
        request_state = SimpleNamespace(identity=SimpleNamespace(enterprise_id=1), request_id=key)
        # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 attempt_state 场景数据
        attempt_state = attempt_state_from_model(
            attempt, protocol=request.client_type
        )
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 cost_count_before 场景数据
            cost_count_before = await db.scalar(select(func.count()).select_from(UsageCostEntry))
        # 等待 lifecycle.mark_unknown 完成 test_unknown_usage_retains_liability_without_zero_usage_or_cost 此阶段的边界操作
        await lifecycle.mark_unknown(request_state, attempt_state, deadline_at=at + timedelta(minutes=5), at=at)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 saved 场景数据
            saved = await db.get(ProviderAttempt, attempt.id)
            # 核对 saved.may_have_consumed、saved.reconciliation_required、saved.stat… 满足 unknown_usage_retains_liability_w…
            assert saved.status == "unknown_usage" and saved.may_have_consumed and saved.reconciliation_required
            # 为 unknown_usage_retains_liability_without_zero_usage_or_cost 准备 remaining 场景数据
            remaining = await db.get(QuotaReservation, reservation.id)
            # 核对 remaining.status 满足 unknown_usage_retains_liability_without_zero_usage_or_cost 的预期契约
            assert remaining.status == "active"
            # 核对 remaining.remaining_reserved_quota_eq、reservation.authorized_quo… 满足 unknown_usage_retains_liability_w…
            assert remaining.remaining_reserved_quota_eq == reservation.authorized_quota_eq > 0
            # 核对 remaining.settled_quota_eq、remaining.released_unused_quota_eq 满足 unknown_usage_retains_liability_witho…
            assert remaining.settled_quota_eq == remaining.released_unused_quota_eq == 0
            # 核对 db.scalar、select(…).select_from(…).where、UsageRecord.request_id、… 满足 unknown_usage_retains_liability_w…
            assert (
                await db.scalar(select(func.count()).select_from(UsageRecord).where(UsageRecord.request_id == key)) == 0
            )
            # 核对 cost_count_before、db.scalar、select(…).select_from、UsageCostEntry… 满足 unknown_usage_retains_liability_w…
            assert await db.scalar(select(func.count()).select_from(UsageCostEntry)) == cost_count_before
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_unknown_usage_retains_liability_without_zero_usage_or_cost 结束后继续占用该资源
        await engine.dispose()
