"""CR-12/13 production HTTP and consumer regressions in an owned disposable MySQL schema."""

# Reuse only inert acceptance fixtures and real database/API boundaries.
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_review_costing_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_review_costing_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_review_costing_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_review_costing_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid 依赖，使 test_review_costing_mysql 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_review_costing_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import SubscriptionClosingService

# 复用真实实现 app.domains.costing.background，避免在本模块复制其规则
from app.domains.costing.background import UsageValuedCostingConsumer

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import UsageValuedEvent

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    ProviderAccountCostVersion,
    SubscriptionBillingCycle,
    UsageCostEntry,
    UsageCostProjection,
)

# 复用真实实现 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import SqlAlchemyCostingRepository, SqlAlchemyCostingUnitOfWorkFactory

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import case_data, client_for, clone, import_bill

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema

# 复用真实实现 test.unit.test_costing_background，避免在本模块复制其规则
from test.unit.test_costing_background import _payload


# Every case below uses a randomly named fixture schema; no configured business schema is selected.
pytestmark = pytest.mark.integration


async def statement_case(sessions: Any, *, day: int, count: int) -> Any:
    """Create frozen statement-only usage with no placeholder cost entries."""
    # 为 statement_case 准备 start 场景数据
    start = datetime(2026, 8, day, tzinfo=UTC)
    # 为 statement_case 准备 end 场景数据
    end = start + timedelta(days=1)
    # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
    async with sessions() as db, db.begin():
        # 为 statement_case 准备 owner 场景数据
        owner = await db.scalar(select(User).where(User.enterprise_id == 1, User.role == "enterprise_owner"))
        # Published version and facts are fixture input; confirmation and outbox consumption remain real.
        template = await db.get(ProviderAccountCostVersion, 6001)
        # 为 statement_case 准备 version 场景数据
        version = clone(
            template,
            version_no=100 + day,
            pricing_strategy="statement_only",
            status="active",
            settlement_currency="CNY",
            effective_from=start,
            effective_to=end,
            minimum_charge=Decimal(0),
        )
        # 通过 db.add 维护 statement_case 的阶段集合，使后续成员处理基于最新状态
        db.add(version)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 statement_case 准备 template_usage 场景数据
        template_usage = await db.get(UsageRecord, 7401)
        # 为 statement_case 准备 template_request 场景数据
        template_request = await db.scalar(
            select(GatewayRequest).where(GatewayRequest.request_id == template_usage.request_id)
        )
        # 为 statement_case 准备 template_attempt 场景数据
        template_attempt = await db.get(ProviderAttempt, template_usage.provider_attempt_id)
        # 为 statement_case 准备 usages 场景数据
        usages = []
        # 逐轮处理 range、count，使 statement_case 按声明的范围推进
        for index in range(count):
            # New request, attempt and usage identities preserve all fixture foreign-key relationships.
            identity = f"statement-only-{day}-{index}-{uuid.uuid4().hex[:8]}"
            # 通过 db.add 维护 statement_case 的阶段集合，使后续成员处理基于最新状态
            db.add(clone(template_request, request_id=identity, client_idempotency_key=identity))
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 statement_case 准备 attempt 场景数据
            attempt = clone(
                template_attempt,
                request_id=identity,
                cost_version_id_at_dispatch=version.id,
                prepared_at=start,
                dispatch_started_at=start,
                first_byte_at=start,
                terminal_at=start + timedelta(seconds=1),
            )
            # 通过 db.add 维护 statement_case 的阶段集合，使后续成员处理基于最新状态
            db.add(attempt)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 为 statement_case 准备 usage 场景数据
            usage = clone(
                template_usage,
                request_id=identity,
                provider_attempt_id=attempt.id,
                fact_key=identity,
                fact_payload_hash=uuid.uuid4().hex * 2,
            )
            # 通过 db.add 维护 statement_case 的阶段集合，使后续成员处理基于最新状态
            db.add(usage)
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 通过 usages.append 维护 statement_case 的阶段集合，使后续成员处理基于最新状态
            usages.append(usage)
        # 将 SimpleNamespace、owner、start、end、usages 交还调用方，作为 statement_case 的处理结果
        return SimpleNamespace(owner=owner, start=start, end=end, usages=usages, cycle=None, version=version)


async def consume_usage(sessions: Any, usage: Any) -> Any:
    """Deliver the real usage event to the SQL unit of work, including replay."""
    # The event envelope points to real immutable facts; load_context rechecks database bindings.
    payload = {
        **_payload(usage_id=usage.id),
        "request_id": usage.request_id,
        "provider_attempt_id": usage.provider_attempt_id,
        "provider_account_id": usage.provider_account_id,
        "accounted_at": usage.accounted_at.isoformat(),
    }
    # 将 UsageValuedCostingConsumer(…).consume、payload、UsageVa… 交还调用方，作为 consume_usage 的处理结果
    return await UsageValuedCostingConsumer(SqlAlchemyCostingUnitOfWorkFactory(sessions)).consume(
        event_id=f"review-cost-{usage.id}",
        payload_hash="a" * 64,
        payload=payload,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "count", "day"),
    [
        ("legacy", 1, 20),
        ("legacy", 0, 21),
        ("preview", 1, 22),
        ("preview", 2, 23),
        ("preview", 0, 24),
    ],
)
async def test_statement_only_confirmation_is_reachable_and_replay_safe(
    settlement_schema: Any, mode: Any, count: Any, day: Any
) -> None:
    """Confirm official bill cost without an accrual, then replay both apply and outbox delivery."""
    # 为 statement_only_confirmation_is_reachable_and_replay_safe 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 statement_only_confirmation_is_reachable_and_replay_safe 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 statement_only_confirmation_is_reachable_and_replay_safe 准备 case 场景数据
        case = await statement_case(sessions, day=day, count=count)
        # 逐轮处理 case.usages，使 test_statement_only_confirmation_is_reachable_and_replay_safe 按声明的范围推进
        for usage in case.usages:
            # 保留 result 的实际执行结果，供 statement_only_confirmation_is_reachable_and_replay_safe 核对行为
            result = await consume_usage(sessions, usage)
            # 核对 result.status、result.failure_code 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
            assert result.status == "pending" and result.failure_code == "provider_statement_pending"
        # 将数据库操作限定在 client_for(sessions, case.owner) 的生命周期内，由上下文完成退出处理
        async with client_for(sessions, case.owner) as client:
            # 为 statement_only_confirmation_is_reachable_and_replay_safe 准备 (batch, spec) 场景数据
            batch, spec = await import_bill(client, case, amount="3.000001", currency="CNY")
            # 为 statement_only_confirmation_is_reachable_and_replay_safe 准备 path 场景数据
            path = f"/api/v1/reconciliation/batches/{batch}"
            # 依据 mode 区分处理路径，保证 test_statement_only_confirmation_is_reachable_and_replay_safe 只执行适用分支
            if mode == "legacy":
                # Public match endpoint can link a usage without supplying a fictitious cost entry.
                response = await client.post(
                    f"{path}/match",
                    json={
                        "statement_item_id": spec["statement_item_id"],
                        "usage_record_id": case.usages[0].id if count else None,
                        "difference_type": "payg_statement" if count else "unallocated",
                        "allocation_scope": "request" if count else "account",
                        "status": "confirmed",
                        "evidence_snapshot": {"cost_version_id": case.version.id},
                    },
                )
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # New aggregate path exposes the full bill and allocation before confirmation.
                preview = await client.post(f"{path}/settlement-preview", json=spec)
                # 核对 preview.status_code 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
                assert preview.status_code == 200, preview.text
                # 为 statement_only_confirmation_is_reachable_and_replay_safe 准备 plan 场景数据
                plan = preview.json()["data"]
                # 核对 Decimal、plan 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
                assert Decimal(plan["original_base"]) == 0
                # 核对 len、max、count、plan 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
                assert len(plan["lines"]) == max(count, 1)
                # 保留 response 的实际执行结果，供 statement_only_confirmation_is_reachable_and_replay_safe 核对行为
                response = await client.post(
                    f"{path}/settlement-match", json={**spec, "expected_plan_hash": plan["plan_hash"]}
                )
            # 核对 response.status_code 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
            assert response.status_code == 201, response.text
            # Two independent HTTP transactions must converge on one set of immutable costs.
            results = await asyncio.gather(*(client.post(f"{path}/apply-cost-adjustments") for _ in range(2)))
            # 核对 all、row.status_code、results 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
            assert all(row.status_code == 200 for row in results), [row.text for row in results]
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 按查询约定提取 entries，让后续逻辑区分空结果和实际记录
            entries = (
                await db.scalars(
                    select(UsageCostEntry).where(
                        UsageCostEntry.source_statement_item_id == spec["statement_item_id"],
                    )
                )
            ).all()
            # 核对 len、entries、max、count 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
            assert len(entries) == max(count, 1)
            # 核对 all、row.entry_type、entries 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
            assert all(row.entry_type == "statement_usage" for row in entries)
            # 核对 sum、Decimal、row.base_amount、entries 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
            assert sum(row.base_amount for row in entries) == Decimal("3.000001")
            # 依据 count 区分处理路径，保证 test_statement_only_confirmation_is_reachable_and_replay_safe 只执行适用分支
            if not count:
                # 核对 entries[索引].usage_record_id、entries 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预…
                assert entries[0].usage_record_id is None
        # 逐轮处理 case.usages，使 test_statement_only_confirmation_is_reachable_and_replay_safe 按声明的范围推进
        for usage in case.usages:
            # Late costing events cannot turn an officially confirmed statement into pending again.
            assert (await consume_usage(sessions, usage)).status == "valued"
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 statement_only_confirmation_is_reachable_and_replay_safe 准备 projection 场景数据
                projection = await db.scalar(
                    select(UsageCostProjection).where(UsageCostProjection.usage_record_id == usage.id)
                )
                # 核对 projection 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
                assert projection is not None
                # 核对 projection.costing_status、projection.reconciliation_status 满足 statement_only_confirmation_is_reach…
                assert projection.costing_status == "valued" and projection.reconciliation_status == "confirmed"
                # 核对 projection.recognized_base_cost、projection.statement_confirmed_b… 满足 statement_only_confirmation_i…
                assert projection.recognized_base_cost == projection.statement_confirmed_base_cost
                # 核对 projection.failure_code 满足 statement_only_confirmation_is_reachable_and_replay_safe 的预期契约
                assert projection.failure_code is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The schema fixture owns teardown after all sessions close.
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(("first_delivery", "day"), [(False, 25), (True, 26)])
async def test_subscription_close_survives_late_delivery(settlement_schema: Any, first_delivery: Any, day: Any) -> None:
    """Run real closing, then deliver or redeliver an event using the frozen subscription version."""
    # 为 subscription_close_survives_late_delivery 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 subscription_close_survives_late_delivery 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 subscription_close_survives_late_delivery 准备 case 场景数据
        case = await case_data(sessions, day=day, subscription=True)
        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
        async with sessions() as db, db.begin():
            # 逐轮处理 case.usages，使 test_subscription_close_survives_late_delivery 按声明的范围推进
            for usage in case.usages:
                # The shared closing fixture predates dispatch cost binding; supply its actual cycle version.
                attempt = await db.get(ProviderAttempt, usage.provider_attempt_id)
                # 核对 attempt 满足 subscription_close_survives_late_delivery 的预期契约
                assert attempt is not None
                # 为 subscription_close_survives_late_delivery 准备 attempt.cost_version_id_at_dispatch 场景数据
                attempt.cost_version_id_at_dispatch = case.cycle.cost_version_id
                # 依据 first_delivery 区分处理路径，保证 test_subscription_close_survives_late_delivery 只执行适用分支
                if first_delivery:
                    # Remove only the derived projection to model an outbox first delivery after closing.
                    await db.execute(delete(UsageCostProjection).where(UsageCostProjection.usage_record_id == usage.id))
        # 逐轮处理 case.usages，使 test_subscription_close_survives_late_delivery 按声明的范围推进
        for usage in case.usages:
            # 核对 Await.status、consume_usage、sessions、usage 满足 subscription_close_survives_late_delivery 的预期契约
            assert (await consume_usage(sessions, usage)).status == "valued"
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 subscription_close_survives_late_delivery 准备 projection 场景数据
                projection = await db.scalar(
                    select(UsageCostProjection).where(UsageCostProjection.usage_record_id == usage.id)
                )
                # 核对 projection 满足 subscription_close_survives_late_delivery 的预期契约
                assert projection is not None
                # 核对 projection.pending_subscription_allocation 满足 subscription_close_survives_late_delivery 的预期契约
                assert not projection.pending_subscription_allocation
                # 核对 projection.recognized_base_cost、Decimal 满足 subscription_close_survives_late_delivery 的预期契约
                assert projection.recognized_base_cost == Decimal("35")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Always release engine connections before dropping the owned schema.
        await engine.dispose()


# 锁定读取状态后，金额查询也必须跳出关账前的 MySQL REPEATABLE READ 快照。
@pytest.mark.asyncio
async def test_subscription_consumer_snapshot_before_close_keeps_allocation(
    settlement_schema: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pause the actual consumer repository after load_context while the real closer commits in another session."""
    # 为 subscription_consumer_snapshot_before_close_keeps_allocation 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 subscription_consumer_snapshot_before_close_keeps_allocation 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 subscription_consumer_snapshot_before_close_keeps_allocation 准备 original 场景数据
    original = SubscriptionClosingService.run_batch
    # 为 subscription_consumer_snapshot_before_close_keeps_allocation 准备 frozen 场景数据
    frozen: dict[str, Any] = {}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as consumer_db:
            # 为 subscription_consumer_snapshot_before_close_keeps_allocation 准备 consumer_repository 场景数据
            consumer_repository = SqlAlchemyCostingRepository(consumer_db)

            # 定义异步函数 close_after_snapshot，接收 closer
            async def close_after_snapshot(closer: Any, *args: Any, **kwargs: Any) -> Any:
                # 首次关账前发布准备好的事实，再让另一事务建立尚无分摊分录的一致性快照。
                if not frozen:
                    # 为 close_after_snapshot 准备 db 场景数据
                    db = closer._repository._session
                    # 为 close_after_snapshot 准备 usage 场景数据
                    usage = await db.scalar(
                        select(UsageRecord).where(UsageRecord.request_id.like("bill-27-%")).order_by(UsageRecord.id)
                    )
                    # 为 close_after_snapshot 准备 attempt 场景数据
                    attempt = await db.get(ProviderAttempt, usage.provider_attempt_id)
                    # 为 close_after_snapshot 准备 cycle 场景数据
                    cycle = await db.get(SubscriptionBillingCycle, args[0].unit_id)
                    # 为 close_after_snapshot 准备 attempt.cost_version_id_at_dispatch 场景数据
                    attempt.cost_version_id_at_dispatch = cycle.cost_version_id
                    # 提交事务，使本次数据库变更生效
                    await db.commit()
                    # 为 close_after_snapshot 准备 payload 场景数据
                    payload = {
                        **_payload(usage_id=usage.id),
                        "request_id": usage.request_id,
                        "provider_attempt_id": usage.provider_attempt_id,
                        "provider_account_id": usage.provider_account_id,
                        "accounted_at": usage.accounted_at.isoformat(),
                    }
                    # 为 close_after_snapshot 准备 event 场景数据
                    event = UsageValuedEvent.from_outbox(f"snapshot-{usage.id}", "b" * 64, payload)
                    # 为 close_after_snapshot 准备 frozen['event'] 场景数据
                    frozen["event"] = event
                    # 为 close_after_snapshot 准备 frozen['context'] 场景数据
                    frozen["context"] = await consumer_repository.load_context(event)
                    # 核对 consumer_db.scalar、select(…).select_from(…).where、UsageCostEntry… 满足 close_after_snapshot 的预期契约
                    assert (
                        await consumer_db.scalar(
                            select(func.count())
                            .select_from(UsageCostEntry)
                            .where(
                                UsageCostEntry.usage_record_id == usage.id,
                            )
                        )
                        == 0
                    )
                # 将 original、closer、args、kwargs 交还调用方，作为 close_after_snapshot 的处理结果
                return await original(closer, *args, **kwargs)

            # 为 subscription_consumer_snapshot_before_close_keeps_allocation 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(SubscriptionClosingService, "run_batch", close_after_snapshot)
            # 等待 case_data 完成 test_subscription_consumer_snapshot_before_close_keeps_allocation 此阶段的边界操作
            await case_data(sessions, day=27, subscription=True)
            # 消费器继续执行相同仓储写入，必须同时保留已关闭状态和已提交分摊金额。
            projection = await consumer_repository.set_usage_projection(
                frozen["event"],
                context=frozen["context"],
                costing_status="pending",
                pending_subscription=True,
            )
            # 核对 projection.costing_status、projection.pending_subscription_alloca… 满足 subscription_consumer_snapshot_be…
            assert projection.costing_status == "valued" and not projection.pending_subscription_allocation
            # 核对 projection.recognized_base_cost、Decimal 满足 subscription_consumer_snapshot_before_close_keeps_allocatio…
            assert projection.recognized_base_cost == Decimal("35")
            # 请求级汇总必须消费同一事务重建后的实际金额。
            request_projection = await consumer_repository.rebuild_request_projection(
                1,
                frozen["event"].request_id,
                at=datetime(2026, 9, 12, tzinfo=UTC),
            )
            # 核对 request_projection.costing_status 满足 subscription_consumer_snapshot_before_close_keeps_allocation 的预期契约
            assert request_projection.costing_status == "valued"
            # 核对 request_projection.recognized_base_cost、Decimal 满足 subscription_consumer_snapshot_before_close_keeps_a…
            assert request_projection.recognized_base_cost == Decimal("35")
            # 提交事务，使本次数据库变更生效
            await consumer_db.commit()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_subscription_consumer_snapshot_before_close_keeps_allocation 结束后继续占用该资源
        await engine.dispose()
