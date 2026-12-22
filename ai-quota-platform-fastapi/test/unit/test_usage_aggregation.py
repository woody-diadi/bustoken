"""Paged aggregation preserves signed facts, currencies and tenant/day boundaries."""

# Execute production cost SQL in private SQLite while recording fact-query page contracts.
from collections import Counter

# 装配 datetime, timedelta 依赖，使 test_usage_aggregation 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 test_usage_aggregation 使用标准接口完成其职责
from decimal import Decimal

# 装配 sqlite3 依赖，使 test_usage_aggregation 使用标准接口完成其职责
import sqlite3

# 装配 SimpleNamespace 依赖，使 test_usage_aggregation 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_usage_aggregation 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import sqlite

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import usage_aggregation as aggregation

# 复用真实实现 test.unit.test_be08_background_acceptance，避免在本模块复制其规则
from test.unit.test_be08_background_acceptance import Result, usage_record


class Session:
    """Controlled facts plus executable ledger SQL, with no deployment connections."""

    # 定义函数 __init__，接收 self, records, entries
    def __init__(self, records: list, entries: list) -> None:
        # Ledger columns match the production expression; invalid cross-tenant rows test explicit ownership.
        self.records = records
        # 为 __init__ 准备 self.counts 场景数据
        self.counts: Counter = Counter()
        # 为 __init__ 准备 self.added 场景数据
        self.added: list = []
        # 为 __init__ 准备 self.new 场景数据
        self.new: list = []
        # 为 __init__ 准备 self.queries 场景数据
        self.queries: list = []
        # 为 __init__ 准备 self.db 场景数据
        self.db = sqlite3.connect(":memory:")
        # 调用 self.db.execute 完成 __init__ 此阶段的边界操作
        self.db.execute(
            "CREATE TABLE usage_cost_entries (enterprise_id INT, usage_record_id INT, "
            "base_currency TEXT, direction TEXT, base_amount NUMERIC, source_statement_item_id INT, occurred_at DATETIME)"
        )
        # 调用 self.db.executemany 完成 __init__ 此阶段的边界操作
        self.db.execute(
            "CREATE TABLE usage_records (enterprise_id INT, id INT, project_id INT, user_primary_department_id INT)"
        )
        self.db.executemany(
            "INSERT INTO usage_records VALUES (?,?,?,?)",
            [(r.enterprise_id, r.id, r.project_id, r.user_primary_department_id) for r in records],
        )
        dates = {r.id: r.accounted_at.isoformat(sep=" ", timespec="microseconds") for r in records}
        self.db.executemany(
            "INSERT INTO usage_cost_entries VALUES (?,?,?,?,?,?,?)",
            [(*entry, dates.get(entry[1])) for entry in entries],
        )

    async def execute(self, statement, parameters=None):
        """Execute cost expressions and independently apply compiled fact keyset bounds."""
        # Capture batched projection values without simulating generated IDs or database execution.
        if parameters is not None:
            # 复用真实实现 app.domains.analytics.models，避免在本模块复制其规则
            from app.domains.analytics.models import ActiveSubjectDaily, ProjectDepartmentDaily

            # 按此处筛选与映射规则准备 models，限定后续处理的数据范围
            models = {model.__tablename__: model for model in (ActiveSubjectDaily, ProjectDepartmentDaily)}
            # 通过 self.added.extend 维护 execute 的阶段集合，使后续成员处理基于最新状态
            self.added.extend(models[statement.table.name](**row) for row in parameters)
            # 将 Result 交还调用方，作为 execute 的处理结果
            return Result()

        # Captured statements expose page limits, ownership and loaded-column contracts.
        self.queries.append(statement)
        # 为 execute 准备 sql 场景数据
        sql = str(statement.compile(dialect=sqlite.dialect(), compile_kwargs={"literal_binds": True}))
        # 依据 sql.startswith 区分处理路径，保证 execute 只执行适用分支
        if sql.startswith("SELECT") and "FROM usage_cost_entries" in sql:
            # 推进 self.counts['cost'] 的累计状态，让后续判定包含本轮处理结果
            self.counts["cost"] += 1
            # 将 Result、self.db.execute(…).fetchall、self.db.execute、sql 交还调用方，作为 execute 的处理结果
            return Result(self.db.execute(sql).fetchall())
        # 依据 sql.startswith 区分处理路径，保证 execute 只执行适用分支
        if sql.startswith("SELECT"):
            # 为 execute 准备 params 场景数据
            params = statement.compile().params
            # 推进 self.counts['facts'] 的累计状态，让后续判定包含本轮处理结果
            self.counts["facts"] += 1
            # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
            rows = [
                record
                for record in self.records
                if record.enterprise_id == params["enterprise_id_1"]
                and params["accounted_at_1"] <= record.accounted_at < params["accounted_at_2"]
            ]
            # Equal-time IDs must survive a page boundary exactly once.
            if "accounted_at_3" in params:
                # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
                rows = [
                    record
                    for record in rows
                    if (record.accounted_at, record.id) > (params["accounted_at_3"], params["id_1"])
                ]
            # 将 Result、sorted、rows、params、record.accounted_at 交还调用方，作为 execute 的处理结果
            return Result(sorted(rows, key=lambda record: (record.accounted_at, record.id))[: params["param_1"]])
        # 推进 self.counts['delete_' + statement.table.name] 的累计状态，让后续判定包含本轮处理结果
        self.counts["delete_" + statement.table.name] += 1
        # 将 Result 交还调用方，作为 execute 的处理结果
        return Result()

    async def scalar(self, statement):
        """An existing watermark keeps this fake focused on aggregation."""
        # Freshness/version behavior remains production code.
        return SimpleNamespace(version=1)

    def add(self, row) -> None:
        """Capture every written projection for behavioral assertions."""
        # 通过 self.added.append 维护 add 的阶段集合，使后续成员处理基于最新状态
        self.added.append(row)
        # 通过 self.new.append 维护 add 的阶段集合，使后续成员处理基于最新状态
        self.new.append(row)

    async def flush(self) -> None:
        """Clear pending output without simulating a transaction commit."""
        # 推进 self.counts['flush'] 的累计状态，让后续判定包含本轮处理结果
        self.counts["flush"] += 1
        # 通过 self.new.clear 维护 flush 的阶段集合，使后续成员处理基于最新状态
        self.new.clear()


@pytest.mark.asyncio
async def test_day_pages_reused_across_hours_dimensions_and_replay(monkeypatch) -> None:
    """Cross-page reversals and same timestamps cannot be lost or prematurely clamped."""
    # Tiny pages force cursor boundaries; a reversal-only hour exposes invalid hourly-sum implementations.
    monkeypatch.setattr(aggregation, "FACT_PAGE_SIZE", 2)
    # 为 day_pages_reused_across_hours_dimensions_and_replay 准备 start 场景数据
    start = datetime(2026, 9, 25)
    # 按此处筛选与映射规则准备 records，限定后续处理的数据范围
    records = [
        usage_record(i, kind="reversal" if i == 2 else "usage", project_id=20 if i < 3 else 21) for i in (1, 2, 3)
    ]
    # 逐轮处理 records，使 test_day_pages_reused_across_hours_dimensions_and_replay 按声明的范围推进
    for record in records:
        # 为 day_pages_reused_across_hours_dimensions_and_replay 准备 record.accounted_at 场景数据
        record.accounted_at = start + timedelta(hours=record.id)
    # 为 day_pages_reused_across_hours_dimensions_and_replay 准备 session 场景数据
    session = Session(
        records,
        [
            (7, 1, "USD", "debit", 10, None),
            (7, 2, "USD", "credit", 3, 99),
            (7, 3, "USD", "debit", 2, 99),
            (8, 1, "EUR", "debit", 999, None),
        ],
    )
    # 按此处筛选与映射规则准备 buckets，限定后续处理的数据范围
    buckets = {(7, record.accounted_at) for record in records}
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 aggregation.rebuild_usage_buckets 完成 test_day_pages_reused_across_hours_dimensions_and_replay 此阶段的边界操作
        await aggregation.rebuild_usage_buckets(session, buckets, watermark_at=start + timedelta(hours=4))
        # 为 day_pages_reused_across_hours_dimensions_and_replay 准备 daily 场景数据
        daily = next(row for row in session.added if type(row).__name__ == "UsageDaily")
        # 按此处筛选与映射规则准备 hourly，限定后续处理的数据范围
        hourly = [row for row in session.added if type(row).__name__ == "UsageHourly"]
        # 核对 session.counts 满足 day_pages_reused_across_hours_dimensions_and_replay 的预期契约
        assert session.counts["facts"] == 2 and session.counts["cost"] == 1
        assert [row.recognized_base_cost for row in hourly] == [10, -3, 2]
        # 核对 session.counts 满足 day_pages_reused_across_hours_dimensions_and_replay 的预期契约
        assert session.counts["delete_usage_daily"] == session.counts["delete_project_department_daily"] == 1
        # 核对 daily.request_count、sum、row.request_count、hourly 满足 day_pages_reused_across_hours_dimensions_and_replay 的预…
        assert daily.request_count == 1 and sum(row.request_count for row in hourly) == 2
        # 核对 daily.recognized_base_cost、daily.statement_confirmed_base_cost 满足 day_pages_reused_across_hours_dimensions…
        assert daily.recognized_base_cost == 9 and daily.statement_confirmed_base_cost == -1
        # 核对 daily.base_currency 满足 day_pages_reused_across_hours_dimensions_and_replay 的预期契约
        assert daily.base_currency == "USD"
        # Replaying the same input replaces projections rather than accumulating costs.
        session.added.clear()
        # 等待 aggregation.rebuild_usage_buckets 完成 test_day_pages_reused_across_hours_dimensions_and_replay 此阶段的边界操作
        await aggregation.rebuild_usage_buckets(session, buckets, watermark_at=start + timedelta(hours=5))
        # 核对 next(…).recognized_base_cost、next、row、session.added、type(…).__na… 满足 day_pages_reused_across_hours_dimensi…
        assert next(row for row in session.added if type(row).__name__ == "UsageDaily").recognized_base_cost == 9
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 session.db.close 的资源收尾，避免 test_day_pages_reused_across_hours_dimensions_and_replay 结束后继续占用该资源
        session.db.close()


@pytest.mark.asyncio
async def test_equal_timestamp_keyset_and_tenant_day_isolation(monkeypatch) -> None:
    """All equal-time IDs, another tenant and a late day retain separate projections."""
    # 为 equal_timestamp_keyset_and_tenant_day_isolation 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(aggregation, "FACT_PAGE_SIZE", 2)
    # 为 equal_timestamp_keyset_and_tenant_day_isolation 准备 start 场景数据
    start = datetime(2026, 9, 25)
    # 按此处筛选与映射规则准备 records，限定后续处理的数据范围
    records = [usage_record(i) for i in range(1, 6)]
    # 逐轮处理 records，使 test_equal_timestamp_keyset_and_tenant_day_isolation 按声明的范围推进
    for record in records:
        # 为 equal_timestamp_keyset_and_tenant_day_isolation 准备 record.accounted_at 场景数据
        record.accounted_at = start
    # 为 equal_timestamp_keyset_and_tenant_day_isolation 准备 records[-1].enterprise_id 场景数据
    records[-1].enterprise_id = 8
    # 为 equal_timestamp_keyset_and_tenant_day_isolation 准备 records[-2].accounted_at 场景数据
    records[-2].accounted_at = start - timedelta(days=1)
    # 为 equal_timestamp_keyset_and_tenant_day_isolation 准备 session 场景数据
    session = Session(records, [])
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 aggregation.rebuild_usage_buckets 完成 test_equal_timestamp_keyset_and_tenant_day_isolation 此阶段的边界操作
        await aggregation.rebuild_usage_buckets(
            session, {(7, start), (7, start - timedelta(days=1)), (8, start)}, watermark_at=start + timedelta(hours=1)
        )
        # 按此处筛选与映射规则准备 rows，限定后续处理的数据范围
        rows = {
            (row.enterprise_id, row.bucket_date): row for row in session.added if type(row).__name__ == "UsageDaily"
        }
        # 核对 rows[索引].request_count、rows、start.date 满足 equal_timestamp_keyset_and_tenant_day_isolation 的预期契约
        assert rows[(7, start.date())].request_count == 3
        # 核对 rows[索引].request_count、rows、BinOp.date、start、timedelta 满足 equal_timestamp_keyset_and_tenant_day_isolation …
        assert rows[(7, (start - timedelta(days=1)).date())].request_count == 1
        # 核对 rows[索引].request_count、rows、start.date 满足 equal_timestamp_keyset_and_tenant_day_isolation 的预期契约
        assert rows[(8, start.date())].request_count == 1
        # 核对 all、row、row.base_currency、row.recognized_base_cost、rows.values 满足 equal_timestamp_keyset_and_tenant_day_is…
        assert all(row.base_currency is None and row.recognized_base_cost == 0 for row in rows.values())
        # The projection loader must omit potentially large evidence JSON from each page.
        fact_sql = [str(query) for query in session.queries if str(query).startswith("SELECT usage_records")]
        # 核对 fact_sql、all、sql 满足 equal_timestamp_keyset_and_tenant_day_isolation 的预期契约
        assert fact_sql and all("routing_snapshot" not in sql for sql in fact_sql)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 session.db.close 的资源收尾，避免 test_equal_timestamp_keyset_and_tenant_day_isolation 结束后继续占用该资源
        session.db.close()


@pytest.mark.asyncio
async def test_zero_net_second_currency_rejected_before_projection_writes() -> None:
    """Zero-value currencies cannot be silently discarded during map reduction."""
    # 为 zero_net_second_currency_rejected_before_projection_writes 准备 record 场景数据
    record = usage_record(1)
    # 为 zero_net_second_currency_rejected_before_projection_writes 准备 session 场景数据
    session = Session(
        [record], [(7, 1, "USD", "debit", 1, None), (7, 1, "EUR", "debit", 1, None), (7, 1, "EUR", "credit", 1, None)]
    )
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 zero_net_second_currency_rejected_before_projection_writes 通过
        with pytest.raises(RuntimeError, match="actual_cost_base_currency_mismatch"):
            # 等待 aggregation.rebuild_usage_buckets 完成 test_zero_net_second_currency_rejected_before_projection_writes 此…
            await aggregation.rebuild_usage_buckets(
                session, {(7, record.accounted_at.replace(minute=0))}, watermark_at=record.accounted_at
            )
        # 核对 session.added、any、key.startswith、session.counts 满足 zero_net_second_currency_rejected_before_projection_wri…
        assert not session.added and not any(key.startswith("delete_") for key in session.counts)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 session.db.close 的资源收尾，避免 test_zero_net_second_currency_rejected_before_projection_writes 结束后继续占用该资源
        session.db.close()


@pytest.mark.asyncio
async def test_statement_cost_pages_deduplicate_ids_and_preserve_negative_totals(monkeypatch) -> None:
    """Frozen statements use the same tenant-safe bounded ledger path as daily reports."""
    # 为 statement_cost_pages_deduplicate_ids_and_preserve_negative_totals 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(aggregation, "FACT_PAGE_SIZE", 2)
    # 按此处筛选与映射规则准备 records，限定后续处理的数据范围
    records = [usage_record(i) for i in (1, 2, 3)]
    # 为 statement_cost_pages_deduplicate_ids_and_preserve_negative_totals 准备 session 场景数据
    session = Session(records, [(7, i, "USD", "credit", i, i) for i in (1, 2, 3)])
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 result 的实际执行结果，供 statement_cost_pages_deduplicate_ids_and_preserve_negative_totals 核对行为
        result = await aggregation._cost_measures(session, [*records, records[0]])
        # 核对 result、Decimal 满足 statement_cost_pages_deduplicate_ids_and_preserve_negative_totals 的预期契约
        assert result["recognized_base_cost"] == result["statement_confirmed_base_cost"] == Decimal("-6")
        # 核对 session.counts 满足 statement_cost_pages_deduplicate_ids_and_preserve_negative_totals 的预期契约
        assert session.counts["cost"] == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 session.db.close 的资源收尾，避免 test_statement_cost_pages_deduplicate_ids_and_preserve_negative_totals 结束后继续占用该资源
        session.db.close()


@pytest.mark.asyncio
async def test_scalar_pages_preserve_typed_values_and_enterprise_guard(monkeypatch) -> None:
    """Real mapped-column execution must avoid ORM loads without losing types or tenant criteria."""

    # A private SQLite table contains exactly the existing projection columns; no deployment engine is used.
    from sqlalchemy import Column, MetaData, Table, event, select

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.orm import load_only

    # 复用真实实现 app.core.database，避免在本模块复制其规则
    from app.core.database import EnterpriseAwareAsyncSession

    # 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
    from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

    # 复用真实实现 app.domains，避免在本模块复制其规则
    from app.domains import background_runtime as runtime

    # 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
    from app.domains.accounting.models import UsageRecord

    # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 engine 场景数据
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 metadata 场景数据
    metadata = MetaData()
    # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 table 场景数据
    table = Table(
        "usage_records",
        metadata,
        *(
            Column(name, UsageRecord.__table__.c[name].type, primary_key=name == "id")
            for name in aggregation.FACT_FIELDS
        ),
    )
    # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 prior 场景数据
    prior = (get_current_enterprise_id(), is_current_admin())
    # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 loaded 场景数据
    loaded = []

    # 定义函数 track_load，接收 instance, context
    def track_load(instance, context):
        # Any ORM hydration after the reference read is a regression in both optimized queries.
        loaded.append(instance.id)

    # 调用 event.listen 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
    event.listen(UsageRecord, "load", track_load)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Five same-time facts cross a two-row page, with another tenant and previous-day fact excluded.
        monkeypatch.setattr(aggregation, "FACT_PAGE_SIZE", 2)
        # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 start 场景数据
        start = datetime(2026, 9, 25)
        # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 facts 场景数据
        facts = []
        # 逐轮处理 range，使 test_scalar_pages_preserve_typed_values_and_enterprise_guard 按声明的范围推进
        for identity in range(1, 8):
            # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 record 场景数据
            record = usage_record(identity, kind="reversal" if identity == 3 else "usage")
            # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 record.accounted_at 场景数据
            record.accounted_at = start if identity != 7 else start - timedelta(days=1)
            # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 record.enterprise_id 场景数据
            record.enterprise_id = 8 if identity == 6 else 7
            # 通过 facts.append 维护 test_scalar_pages_preserve_typed_values_and_enterprise_guard 的阶段集合，使后续成员处理基于最新状态
            facts.append({name: getattr(record, name) for name in aggregation.FACT_FIELDS})
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as connection:
            # 等待 connection.run_sync 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
            await connection.run_sync(metadata.create_all)
            # 等待 connection.execute 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
            await connection.execute(table.insert(), facts)
        # 调用 set_enterprise_context 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
        set_enterprise_context(7)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as session:
            # Compare against the original typed ORM projection, including Decimal/date result processors.
            originals = (
                await session.scalars(
                    select(UsageRecord)
                    .options(load_only(*(getattr(UsageRecord, n) for n in aggregation.FACT_FIELDS)))
                    .where(UsageRecord.enterprise_id == 7, UsageRecord.accounted_at == start)
                    .order_by(UsageRecord.id)
                )
            ).all()
            # 按此处筛选与映射规则准备 expected，限定后续处理的数据范围
            expected = [{n: getattr(row, n) for n in aggregation.FACT_FIELDS} for row in originals]
            # 调用 session.expunge_all 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
            session.expunge_all()
            # 通过 loaded.clear 维护 test_scalar_pages_preserve_typed_values_and_enterprise_guard 的阶段集合，使后续成员处理基于最新状态
            loaded.clear()
            # 按此处筛选与映射规则准备 pages，限定后续处理的数据范围
            pages = [page async for page in aggregation.usage_pages(session, enterprise_id=7, day=start.date())]
            # 核对 len、page、pages 满足 scalar_pages_preserve_typed_values_and_enterprise_guard 的预期契约
            assert [len(page) for page in pages] == [2, 2, 1]
            # 核对 expected、dict、row._mapping、page、pages 满足 scalar_pages_preserve_typed_values_and_enterprise_guard 的预期契约
            assert [dict(row._mapping) for page in pages for row in page] == expected
            # 核对 loaded、session.identity_map 满足 scalar_pages_preserve_typed_values_and_enterprise_guard 的预期契约
            assert not loaded and not session.identity_map
            # The explicit other-tenant request must still intersect the EnterpriseAware context.
            assert not [page async for page in aggregation.usage_pages(session, enterprise_id=8, day=start.date())]
            # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 buckets 场景数据
            buckets = set()
            # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 event_row 场景数据
            event_row = SimpleNamespace(payload={"usage_record_id": 6}, event_type="other", aggregate_type="other")
            # 等待 runtime._process_outbox_event 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
            await runtime._process_outbox_event(session, event_row, usage_buckets=buckets, consume_cost=False)
            # 核对 buckets、loaded、session.identity_map 满足 scalar_pages_preserve_typed_values_and_enterprise_guard 的预期契约
            assert not buckets and not loaded and not session.identity_map
            # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 event_row.payload 场景数据
            for payload in ({"other_usage_record_id": 1}, {"usage_record_id": True}):
                event_row.payload = payload
                await runtime._process_outbox_event(session, event_row, usage_buckets=buckets, consume_cost=False)
                assert not buckets
            event_row.payload = {"usage_record_id": 1}
            # 等待 runtime._process_outbox_event 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
            await runtime._process_outbox_event(session, event_row, usage_buckets=buckets, consume_cost=False)
            # 核对 buckets、loaded、session.identity_map、start 满足 scalar_pages_preserve_typed_values_and_enterprise_guard 的…
            assert buckets == {(7, start)} and not loaded and not session.identity_map
            # System/background and administrator contexts retain the original unfiltered metadata behavior.
            for tenant, admin in ((None, False), (7, True)):
                # 调用 set_enterprise_context 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的边界操作
                set_enterprise_context(tenant, admin)
                # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 event_row.payload 场景数据
                event_row.payload = {"usage_record_id": 6}
                # 为 scalar_pages_preserve_typed_values_and_enterprise_guard 准备 visible 场景数据
                visible = set()
                # 等待 runtime._process_outbox_event 完成 test_scalar_pages_preserve_typed_values_and_enterprise_guard 此阶段的…
                await runtime._process_outbox_event(session, event_row, usage_buckets=visible, consume_cost=False)
                # 核对 visible、loaded、session.identity_map、start 满足 scalar_pages_preserve_typed_values_and_enterprise_gua…
                assert visible == {(8, start)} and not loaded and not session.identity_map
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Context restoration and listener removal prevent cross-test tenant or load-event contamination.
        set_enterprise_context(*prior)
        # 通过 event.remove 维护 test_scalar_pages_preserve_typed_values_and_enterprise_guard 的阶段集合，使后续成员处理基于最新状态
        event.remove(UsageRecord, "load", track_load)
        # 完成 engine.dispose 的资源收尾，避免 test_scalar_pages_preserve_typed_values_and_enterprise_guard 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.asyncio
async def test_late_adjustments_and_control_postings_refresh_only_the_posting_day():
    """A posting can refresh an otherwise empty day without duplicating the original request."""
    from app.domains import background_runtime

    record = usage_record(8)
    record.accounted_at = datetime(2026, 8, 10, 12)
    posting = datetime(2026, 9, 12, 17)
    session = Session([record], [(7, 8, "USD", "debit", 10, None)])
    try:
        session.db.executemany(
            "INSERT INTO usage_cost_entries VALUES (?,?,?,?,?,?,?)",
            [
                (7, 8, "USD", "credit", 4, 100, str(posting)),
                (7, None, "USD", "debit", 1, None, str(posting)),
            ],
        )
        buckets = {(7, record.accounted_at)}
        event = SimpleNamespace(
            enterprise_id=7, event_type="cost_posted", payload={"posting_hour": posting.isoformat()}
        )
        await background_runtime._process_outbox_event(session, event, usage_buckets=buckets)
        await background_runtime._process_outbox_event(session, event, usage_buckets=buckets)
        assert buckets == {(7, posting), (7, record.accounted_at)}
        await aggregation.rebuild_usage_buckets(session, buckets, watermark_at=posting + timedelta(hours=1))
        hourly = {item.bucket_start: item for item in session.added if type(item).__name__ == "UsageHourly"}
        assert hourly[record.accounted_at].recognized_base_cost == 10
        assert hourly[posting].request_count == 0
        assert hourly[posting].recognized_base_cost == -3
        assert hourly[posting].statement_confirmed_base_cost == -4
        for model, expected in (("UsageDaily", -3), ("ProjectDepartmentDaily", -4)):
            day = next(
                item for item in session.added if type(item).__name__ == model and item.bucket_date == posting.date()
            )
            assert day.recognized_base_cost == expected and day.request_count == 0
    finally:
        session.db.close()
