"""真实 MySQL 验证开放报表桶在递增时钟下仍满足新鲜度约束。"""

# 标准时钟和 SQL 查询用于独立夹具；不连接部署数据库。
from collections.abc import Iterator

# 装配 datetime, timedelta 依赖，使 test_reporting_freshness_mysql 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 pytest 依赖，使 test_reporting_freshness_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import background_runtime as runtime

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import (
    AccountHealthHourly,
    ActiveSubjectDaily,
    AggregationWatermark,
    ProjectDepartmentDaily,
    UsageDaily,
    UsageHourly,
)

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


@pytest.fixture
def reporting_schema() -> Iterator[str]:
    """仅创建与清理当前测试拥有的随机数据库。"""
    # 业务数据库名称不会进入该夹具的安装或删除路径。
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


@pytest.mark.asyncio
async def test_open_bucket_freshness_with_advancing_clock(
    reporting_schema: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """重放同一开放桶仍可提交，且所有投影的新鲜度不晚于采样水位。"""
    # 引擎仅指向 fixture 拥有的临时数据库，结束时释放全部连接。
    engine = _account_engine(reporting_schema)
    # 为 open_bucket_freshness_with_advancing_clock 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # 使用真实外键、用量和尝试事实，时钟置于其尚未结束的小时内。
            usage = await session.get(UsageRecord, 7401)
            # 为 open_bucket_freshness_with_advancing_clock 准备 attempt 场景数据
            attempt = await session.get(ProviderAttempt, usage.provider_attempt_id)
            # 为 open_bucket_freshness_with_advancing_clock 准备 bucket 场景数据
            bucket = runtime._hour(usage.accounted_at)
            # 为 open_bucket_freshness_with_advancing_clock 准备 current 场景数据
            current = bucket + timedelta(minutes=59)

            def advancing_now() -> datetime:
                """每次读取推进一微秒，避免固定时钟掩盖生产 CHECK 故障。"""
                # 即使相邻调用也有严格顺序，用来复现 freshness 大于 watermark。
                nonlocal current
                # 推进 current 的累计状态，让后续判定包含本轮处理结果
                current += timedelta(microseconds=1)
                # 将 current 交还调用方，作为 advancing_now 的处理结果
                return current

            # 为 open_bucket_freshness_with_advancing_clock 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(runtime, "_now", advancing_now)
            # 两次重建验证插入与既有水位更新路径都能通过真实约束。
            for _ in range(2):
                # 等待 runtime._rebuild_usage_bucket 完成 test_open_bucket_freshness_with_advancing_clock 此阶段的边界操作
                await runtime._rebuild_usage_bucket(session, enterprise_id=usage.enterprise_id, bucket_start=bucket)
                # 等待 runtime._rebuild_account_health_bucket 完成 test_open_bucket_freshness_with_advancing_clock 此阶段的边界操作
                await runtime._rebuild_account_health_bucket(
                    session,
                    enterprise_id=usage.enterprise_id,
                    account_id=attempt.account_id,
                    bucket_start=runtime._hour(attempt.dispatch_started_at),
                )
                # 提交事务，使本次数据库变更生效
                await session.commit()
            # 所有同模式的报表表必须保留有效水位；真实提交已执行全部 CHECK。
            for model in (
                UsageHourly,
                UsageDaily,
                ActiveSubjectDaily,
                ProjectDepartmentDaily,
                AccountHealthHourly,
                AggregationWatermark,
            ):
                # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
                rows = (await session.scalars(select(model).where(model.enterprise_id == usage.enterprise_id))).all()
                # 核对 rows 满足 open_bucket_freshness_with_advancing_clock 的预期契约
                assert rows, model.__name__
                # 核对 all、row.data_fresh_until、row.watermark_at、rows 满足 open_bucket_freshness_with_advancing_clock 的预期契约
                assert all(row.data_fresh_until <= row.watermark_at for row in rows), model.__name__
            # 本次小时重建与日维度使用同一采样时刻，不能重新读取更晚的时钟。
            hourly = await session.scalar(select(UsageHourly).where(UsageHourly.bucket_start == bucket))
            # 为 open_bucket_freshness_with_advancing_clock 准备 daily 场景数据
            daily = await session.scalar(select(UsageDaily).where(UsageDaily.bucket_date == bucket.date()))
            # 核对 hourly.watermark_at、daily.watermark_at 满足 open_bucket_freshness_with_advancing_clock 的预期契约
            assert hourly.watermark_at == daily.watermark_at
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 即使断言失败，也不遗留连接阻止临时数据库清理。
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("poison_first", [False, True])
async def test_batch_outbox_real_cost_and_poison_isolation(
    reporting_schema: str, monkeypatch: pytest.MonkeyPatch, poison_first: bool
) -> None:
    """真实成本与报表一并发布，坏载荷独立退避后不阻塞同批正常事件。"""

    # 导入真实消费模型；所有数据仍局限当前测试拥有的随机数据库。
    from unittest.mock import AsyncMock

    # 装配 uuid 依赖，使 test_batch_outbox_real_cost_and_poison_isolation 使用标准接口完成其职责
    import uuid

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import func

    # 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
    from app.domains.accounting.models import GatewayRequest, OutboxEvent

    # 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
    from app.domains.costing.models import UsageCostProjection

    # 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
    from test.integration.test_statement_settlement_mysql import clone

    # 为 batch_outbox_real_cost_and_poison_isolation 准备 engine 场景数据
    engine = _account_engine(reporting_schema)
    # 为 batch_outbox_real_cost_and_poison_isolation 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 复制合法上下文构造两个尚未做成本投影的真实 usage。
            original = await db.get(UsageRecord, 7401)
            # 为 batch_outbox_real_cost_and_poison_isolation 准备 request 场景数据
            request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == original.request_id))
            # 为 batch_outbox_real_cost_and_poison_isolation 准备 attempt 场景数据
            attempt = await db.get(ProviderAttempt, original.provider_attempt_id)
            # 为 batch_outbox_real_cost_and_poison_isolation 准备 now 场景数据
            now = runtime._hour(original.accounted_at) + timedelta(minutes=45)
            # 依据 poison_first 区分处理路径，保证 test_batch_outbox_real_cost_and_poison_isolation 只执行适用分支
            if poison_first:
                # 坏载荷排在最前，验证回退只退避坏事件且保持其未发布。
                db.add(
                    OutboxEvent(
                        event_id="poison",
                        enterprise_id=1,
                        aggregate_type="usage",
                        aggregate_id="missing",
                        event_type="usage_valued",
                        payload_hash="f" * 64,
                        payload={},
                        occurred_at=now,
                        available_at=now,
                    )
                )
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
            # 逐轮处理 range，使 test_batch_outbox_real_cost_and_poison_isolation 按声明的范围推进
            for index in range(2):
                # 为 batch_outbox_real_cost_and_poison_isolation 准备 identity 场景数据
                identity = f"batch-{index}-{uuid.uuid4().hex[:8]}"
                # 通过 db.add 维护 test_batch_outbox_real_cost_and_poison_isolation 的阶段集合，使后续成员处理基于最新状态
                db.add(clone(request, request_id=identity, client_idempotency_key=identity))
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 batch_outbox_real_cost_and_poison_isolation 准备 copied_attempt 场景数据
                copied_attempt = clone(attempt, request_id=identity)
                # 通过 db.add 维护 test_batch_outbox_real_cost_and_poison_isolation 的阶段集合，使后续成员处理基于最新状态
                db.add(copied_attempt)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 batch_outbox_real_cost_and_poison_isolation 准备 usage 场景数据
                usage = clone(
                    original,
                    request_id=identity,
                    provider_attempt_id=copied_attempt.id,
                    fact_key=identity,
                    fact_payload_hash=uuid.uuid4().hex * 2,
                )
                # 通过 db.add 维护 test_batch_outbox_real_cost_and_poison_isolation 的阶段集合，使后续成员处理基于最新状态
                db.add(usage)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 使用持久化 usage 的真实冻结数量，避免测试与成本金额算法脱节。
                payload = {
                    name: getattr(usage, name)
                    for name in (
                        "enterprise_id",
                        "request_id",
                        "provider_attempt_id",
                        "provider_account_id",
                        "accounting_kind",
                        "normalized_quantity_snapshot",
                        "correction_group_key",
                    )
                }
                # 通过 payload.update 维护 test_batch_outbox_real_cost_and_poison_isolation 的阶段集合，使后续成员处理基于最新状态
                payload.update(
                    usage_record_id=usage.id,
                    quota_eq_amount=str(usage.quota_eq_amount),
                    accounted_at=usage.accounted_at.isoformat(),
                )
                # 通过 db.add 维护 test_batch_outbox_real_cost_and_poison_isolation 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    OutboxEvent(
                        event_id=identity,
                        enterprise_id=1,
                        aggregate_type="usage",
                        aggregate_id=str(usage.id),
                        event_type="usage_valued",
                        payload_hash=uuid.uuid4().hex * 2,
                        payload=payload,
                        occurred_at=now,
                        available_at=now,
                    )
                )
            # 提交事务，使本次数据库变更生效
            await db.commit()
        # 只观察真实重建调用数，不替换 SQL、成本消费或发布事务。
        rebuild = AsyncMock(wraps=runtime.rebuild_usage_buckets)
        # 为 batch_outbox_real_cost_and_poison_isolation 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(runtime, "rebuild_usage_buckets", rebuild)
        # 为 batch_outbox_real_cost_and_poison_isolation 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(runtime, "async_session", sessions)
        # 为 batch_outbox_real_cost_and_poison_isolation 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(runtime, "_now", lambda: now)
        # 依据 poison_first 区分处理路径，保证 test_batch_outbox_real_cost_and_poison_isolation 只执行适用分支
        if poison_first:
            # 第一次整批失败后逐条识别坏事件，下一次自动跳过其未来 available_at。
            assert await runtime.run_outbox_dispatch_pass() == 0
        # 核对 runtime.run_outbox_dispatch_pass 满足 batch_outbox_real_cost_and_poison_isolation 的预期契约
        assert await runtime.run_outbox_dispatch_pass() == 2
        # 核对 rebuild.await_count 满足 batch_outbox_real_cost_and_poison_isolation 的预期契约
        assert rebuild.await_count == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 发布数与成本投影一致；报表成本包含本批两次独立提交，证明 RR 快照顺序正确。
            events = (await db.scalars(select(OutboxEvent))).all()
            # 核对 sum、event.published_at、events 满足 batch_outbox_real_cost_and_poison_isolation 的预期契约
            assert sum(event.published_at is not None for event in events) == 2
            # 依据 poison_first 区分处理路径，保证 test_batch_outbox_real_cost_and_poison_isolation 只执行适用分支
            if poison_first:
                # 为 batch_outbox_real_cost_and_poison_isolation 准备 bad 场景数据
                bad = next(event for event in events if event.event_id == "poison")
                # 核对 bad.published_at、bad.available_at、now、bad.publish_attempts 满足 batch_outbox_real_cost_and_poison_is…
                assert bad.published_at is None and bad.available_at > now and bad.publish_attempts == 1
            # 核对 db.scalar、select(…).select_from、UsageCostProjection、select、func.… 满足 batch_outbox_real_cost_and_poison…
            assert await db.scalar(select(func.count()).select_from(UsageCostProjection)) == 3
            # 为 batch_outbox_real_cost_and_poison_isolation 准备 cost 场景数据
            cost = await db.scalar(select(func.sum(UsageCostProjection.recognized_base_cost)))
            # 为 batch_outbox_real_cost_and_poison_isolation 准备 hourly 场景数据
            hourly = await db.scalar(select(UsageHourly).where(UsageHourly.bucket_start == runtime._hour(now)))
            # 核对 hourly.request_count、hourly.recognized_base_cost、cost 满足 batch_outbox_real_cost_and_poison_isolation 的…
            assert hourly.request_count == 3 and hourly.recognized_base_cost == cost
        # 已发布批次不会再消费或重复生成投影；坏事件也仍在退避期。
        assert await runtime.run_outbox_dispatch_pass() == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 所有连接退出后由随机 schema fixture 完成受控清理。
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("individual", [False, True])
async def test_outbox_claim_does_not_block_new_event_insert(
    reporting_schema: str, monkeypatch: pytest.MonkeyPatch, individual: bool
) -> None:
    """消费者持锁等待生产者提交的屏障，证明新事件无需等待整个报表事务。"""

    # 并发屏障只控制顺序；锁超时仅把旧范围锁阻塞转成明确的 MySQL 1205。
    import asyncio

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import text

    # 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
    from app.domains.accounting.models import OutboxEvent

    # 为 outbox_claim_does_not_block_new_event_insert 准备 engine 场景数据
    engine = _account_engine(reporting_schema)
    # 为 outbox_claim_does_not_block_new_event_insert 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 outbox_claim_does_not_block_new_event_insert 准备 entered 场景数据
    entered = asyncio.Event()
    # 为 outbox_claim_does_not_block_new_event_insert 准备 inserted 场景数据
    inserted = asyncio.Event()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 outbox_claim_does_not_block_new_event_insert 准备 usage 场景数据
            usage = await db.get(UsageRecord, 7401)
            # 为 outbox_claim_does_not_block_new_event_insert 准备 now 场景数据
            now = runtime._hour(usage.accounted_at) + timedelta(minutes=45)
            # 通过 db.add 维护 test_outbox_claim_does_not_block_new_event_insert 的阶段集合，使后续成员处理基于最新状态
            db.add(
                OutboxEvent(
                    event_id="claim-existing",
                    enterprise_id=1,
                    aggregate_type="usage",
                    aggregate_id=str(usage.id),
                    event_type="projection_test",
                    payload_hash="a" * 64,
                    payload={"usage_record_id": usage.id},
                    occurred_at=now,
                    available_at=now,
                )
            )
            # 提交事务，使本次数据库变更生效
            await db.commit()
        # 单条与批入口分别观察，避免替换不再被批调用的薄封装。
        rebuild_name = "_rebuild_usage_bucket" if individual else "rebuild_usage_buckets"
        # 为 outbox_claim_does_not_block_new_event_insert 准备 real_rebuild 场景数据
        real_rebuild = getattr(runtime, rebuild_name)

        async def blocked_rebuild(*args, **kwargs):
            """保留真实行锁，直到新 outbox INSERT 已完成提交。"""
            # 调用 entered.set 完成 blocked_rebuild 此阶段的边界操作
            entered.set()
            # 等待 asyncio.wait_for 完成 blocked_rebuild 此阶段的边界操作
            await asyncio.wait_for(inserted.wait(), timeout=15)
            # 等待 real_rebuild 完成 blocked_rebuild 此阶段的边界操作
            await real_rebuild(*args, **kwargs)

        async def producer():
            """确认消费者已认领后插入同一到期范围的新事件。"""
            # 等待 asyncio.wait_for 完成 producer 此阶段的边界操作
            await asyncio.wait_for(entered.wait(), timeout=15)
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as db:
                    # 等待 db.execute 完成 producer 此阶段的边界操作
                    await db.execute(text("SET SESSION innodb_lock_wait_timeout=2"))
                    # 通过 db.add 维护 producer 的阶段集合，使后续成员处理基于最新状态
                    db.add(
                        OutboxEvent(
                            event_id="claim-new",
                            enterprise_id=1,
                            aggregate_type="usage",
                            aggregate_id="new",
                            event_type="projection_test",
                            payload_hash="b" * 64,
                            payload={},
                            occurred_at=now,
                            available_at=now,
                        )
                    )
                    # 提交事务，使本次数据库变更生效
                    await db.commit()
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 失败也解除屏障，确保旧码回归不会留下悬挂事务或后台任务。
                inserted.set()

        # 为 outbox_claim_does_not_block_new_event_insert 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(runtime, "async_session", sessions)
        # 为 outbox_claim_does_not_block_new_event_insert 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(runtime, "_now", lambda: now)
        # 为 outbox_claim_does_not_block_new_event_insert 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(runtime, rebuild_name, blocked_rebuild)
        # 为 outbox_claim_does_not_block_new_event_insert 准备 dispatch 场景数据
        dispatch = runtime._run_outbox_dispatch_individual_pass if individual else runtime.run_outbox_dispatch_pass
        # 两端都收尾后才断言；producer 成功提交即证明它不依赖消费事务释放锁。
        results = await asyncio.gather(dispatch(), producer(), return_exceptions=True)
        # 核对 any、isinstance、result、BaseException、results 满足 outbox_claim_does_not_block_new_event_insert 的预期契约
        assert not any(isinstance(result, BaseException) for result in results), results
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).where、OutboxEvent.event_id、select、OutboxEven… 满足 outbox_claim_does_not_block_new_e…
            assert await db.scalar(select(OutboxEvent.id).where(OutboxEvent.event_id == "claim-new")) is not None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_outbox_claim_does_not_block_new_event_insert 结束后继续占用该资源
        await engine.dispose()
