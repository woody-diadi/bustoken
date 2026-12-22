"""Real MySQL proves shared pages publish all affected hours and only one day."""

# Full release fixtures retain real foreign keys and report constraints.
from datetime import timedelta

# 装配 uuid 依赖，使 test_usage_aggregation_mysql 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_usage_aggregation_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import load_only

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import usage_aggregation as aggregation

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import UsageDaily, UsageHourly

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import UsageCostEntry

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


@pytest.mark.asyncio
async def test_multi_hour_pages_share_ledger_and_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read two usage pages but group the three simultaneous postings once, including on replay."""
    # A small page exercises the same production keyset boundary without a large business fixture.
    monkeypatch.setattr(aggregation, "FACT_PAGE_SIZE", 2)
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 multi_hour_pages_share_ledger_and_replay 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 multi_hour_pages_share_ledger_and_replay 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 multi_hour_pages_share_ledger_and_replay 准备 statements 场景数据
        statements: list[str] = []

        # 定义函数 collect，接收 connection, cursor, statement, parameters, context, ex…
        @event.listens_for(engine.sync_engine, "before_cursor_execute")
        def collect(connection, cursor, statement, parameters, context, executemany):
            # Capture statement shape only; no business parameters are retained.
            statements.append(statement)

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as session:
                # 为 multi_hour_pages_share_ledger_and_replay 准备 original 场景数据
                original = await session.get(UsageRecord, 7401)
                # 为 multi_hour_pages_share_ledger_and_replay 准备 attempt 场景数据
                attempt = await session.get(ProviderAttempt, original.provider_attempt_id)
                # 为 multi_hour_pages_share_ledger_and_replay 准备 request 场景数据
                request = await session.scalar(
                    select(GatewayRequest).where(GatewayRequest.request_id == original.request_id)
                )
                # 为 multi_hour_pages_share_ledger_and_replay 准备 ledger 场景数据
                ledger = await session.get(UsageCostEntry, 8701)
                # 为 multi_hour_pages_share_ledger_and_replay 准备 start 场景数据
                start = original.accounted_at.replace(minute=0, second=0, microsecond=0)
                # 为 multi_hour_pages_share_ledger_and_replay 准备 expected_cost 场景数据
                expected_cost = ledger.base_amount * 3
                # 逐轮处理 此处限定的输入，使 test_multi_hour_pages_share_ledger_and_replay 按声明的范围推进
                for offset in (1, 2):
                    # Distinct requests retain valid request/attempt/usage/cost foreign-key chains.
                    identity = "aggregation-" + uuid.uuid4().hex
                    # 通过 session.add 维护 test_multi_hour_pages_share_ledger_and_replay 的阶段集合，使后续成员处理基于最新状态
                    session.add(clone(request, request_id=identity, client_idempotency_key=identity))
                    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                    await session.flush()
                    # 为 multi_hour_pages_share_ledger_and_replay 准备 copied_attempt 场景数据
                    copied_attempt = clone(attempt, request_id=identity)
                    # 通过 session.add 维护 test_multi_hour_pages_share_ledger_and_replay 的阶段集合，使后续成员处理基于最新状态
                    session.add(copied_attempt)
                    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                    await session.flush()
                    # 为 multi_hour_pages_share_ledger_and_replay 准备 usage 场景数据
                    usage = clone(
                        original,
                        request_id=identity,
                        provider_attempt_id=copied_attempt.id,
                        fact_key=identity,
                        fact_payload_hash=uuid.uuid4().hex * 2,
                        accounted_at=original.accounted_at + timedelta(hours=offset),
                    )
                    # 通过 session.add 维护 test_multi_hour_pages_share_ledger_and_replay 的阶段集合，使后续成员处理基于最新状态
                    session.add(usage)
                    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                    await session.flush()
                    # 通过 session.add 维护 test_multi_hour_pages_share_ledger_and_replay 的阶段集合，使后续成员处理基于最新状态
                    session.add(clone(ledger, entry_id=identity, idempotency_key=identity, usage_record_id=usage.id))
                # 提交事务，使本次数据库变更生效
                await session.commit()
            # Typed scalar facts must match the prior ORM result processors without hydrating mapped identities.
            async with sessions() as session:
                # 按查询约定提取 original_rows，让后续逻辑区分空结果和实际记录
                original_rows = (
                    await session.scalars(
                        select(UsageRecord)
                        .options(load_only(*(getattr(UsageRecord, n) for n in aggregation.FACT_FIELDS)))
                        .where(
                            UsageRecord.enterprise_id == 1,
                            UsageRecord.accounted_at >= start.replace(hour=0),
                            UsageRecord.accounted_at < start.replace(hour=0) + timedelta(days=1),
                        )
                        .order_by(UsageRecord.accounted_at, UsageRecord.id)
                    )
                ).all()
                # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
                expected = [{n: getattr(row, n) for n in aggregation.FACT_FIELDS} for row in original_rows]
                # 调用 session.expunge_all 完成 test_multi_hour_pages_share_ledger_and_replay 此阶段的边界操作
                session.expunge_all()
                # 按此处筛选与映射规则准备 pages，限定后续处理的数据范围
                pages = [page async for page in aggregation.usage_pages(session, enterprise_id=1, day=start.date())]
                # 核对 expected、dict、row._mapping、page、pages 满足 multi_hour_pages_share_ledger_and_replay 的预期契约
                assert [dict(row._mapping) for page in pages for row in page] == expected
                # 核对 session.identity_map 满足 multi_hour_pages_share_ledger_and_replay 的预期契约
                assert not session.identity_map
            # Each rebuild uses a fresh session, exactly as independent outbox passes do.
            for _ in range(2):
                # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
                async with sessions() as session:
                    # 通过 statements.clear 维护 test_multi_hour_pages_share_ledger_and_replay 的阶段集合，使后续成员处理基于最新状态
                    statements.clear()
                    # 等待 aggregation.rebuild_usage_buckets 完成 test_multi_hour_pages_share_ledger_and_replay 此阶段的边界操作
                    await aggregation.rebuild_usage_buckets(
                        session,
                        {(1, start + timedelta(hours=n)) for n in range(3)},
                        watermark_at=start + timedelta(days=2),
                    )
                    # 提交事务，使本次数据库变更生效
                    await session.commit()
                    # Neither fact traversal nor cost grouping may retain mapped usage entities.
                    assert not any(isinstance(row, UsageRecord) for row in session.identity_map.values())
                    # 按此处筛选与映射规则准备 facts，限定后续处理的数据范围
                    facts = [
                        sql for sql in statements if sql.lstrip().startswith("SELECT") and "FROM usage_records" in sql
                    ]
                    # 按此处筛选与映射规则准备 costs，限定后续处理的数据范围
                    costs = [
                        sql
                        for sql in statements
                        if sql.lstrip().startswith("SELECT") and "FROM usage_cost_entries" in sql
                    ]
                    # 核对 len、facts、costs 满足 multi_hour_pages_share_ledger_and_replay 的预期契约
                    assert len(facts) == 2 and len(costs) == 1
                    assert "GROUP BY" in costs[0] and "usage_cost_entries.occurred_at" in costs[0]
                    # 核对 all、sql、costs 满足 multi_hour_pages_share_ledger_and_replay 的预期契约
                    assert all("usage_cost_entries.enterprise_id =" in sql for sql in costs)
                    # 核对 all、sql、facts 满足 multi_hour_pages_share_ledger_and_replay 的预期契约
                    assert all("normalized_quantity_snapshot" not in sql for sql in facts)
                    # 为 multi_hour_pages_share_ledger_and_replay 准备 daily 场景数据
                    daily = await session.scalar(select(UsageDaily).where(UsageDaily.bucket_date == start.date()))
                    # 按查询约定提取 hours，让后续逻辑区分空结果和实际记录
                    hours = (
                        await session.scalars(
                            select(UsageHourly).where(
                                UsageHourly.bucket_start.in_([start + timedelta(hours=n) for n in range(3)])
                            )
                        )
                    ).all()
                    # 核对 daily.request_count、daily.recognized_base_cost、expected_cost 满足 multi_hour_pages_share_ledger_…
                    assert daily.request_count == 3 and daily.recognized_base_cost == expected_cost
                    # 核对 len、hours、sum、row.request_count 满足 multi_hour_pages_share_ledger_and_replay 的预期契约
                    assert len(hours) == 3 and sum(row.request_count for row in hours) == 3
                    # 核对 expected_cost、sum、row.recognized_base_cost、hours 满足 multi_hour_pages_share_ledger_and_replay 的…
                    # The usage spans three hours. Its ledger entries share a posting time.
                    assert {row.bucket_start: row.recognized_base_cost for row in hours} == {
                        start: expected_cost,
                        start + timedelta(hours=1): 0,
                        start + timedelta(hours=2): 0,
                    }
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # The fixture can drop its schema only after all engine connections close.
            await engine.dispose()
