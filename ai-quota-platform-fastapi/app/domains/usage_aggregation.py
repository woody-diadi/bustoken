"""Page usage facts once per tenant/day and share ledger results across projections."""

# Callers retain transaction ownership and publish outbox events atomically with projections.
from __future__ import annotations

# 装配 asyncio 依赖，使 usage_aggregation 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator, Iterable 依赖，使 usage_aggregation 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterable

# 装配 dataclass, field 依赖，使 usage_aggregation 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 date, datetime, timedelta 依赖，使 usage_aggregation 使用标准接口完成其职责
from datetime import date, datetime, timedelta

# 装配 Decimal 依赖，使 usage_aggregation 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 usage_aggregation 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 usage_aggregation 使用标准接口完成其职责
import json

# 装配 Any, cast 依赖，使 usage_aggregation 使用标准接口完成其职责
from typing import Any, cast

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, and_, case, delete, extract, func, insert, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Row

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# Per-worker counters expose repeated historical scans without retaining tenant or fact identifiers.
from app.core import performance

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用共享边界 app.domains.analytics.models，避免在本模块复制其规则
from app.domains.analytics.models import (
    ActiveSubjectDaily,
    AggregationWatermark,
    ProjectDepartmentDaily,
    UsageDaily,
    UsageHourly,
)

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import UsageCostEntry


# Bound each fact result and cost IN list; total state remains proportional to output dimensions.
FACT_PAGE_SIZE = 500
# Evidence JSON is not needed by any aggregate and must not be fetched into the page.
FACT_FIELDS = (
    "id",
    "enterprise_id",
    "accounted_at",
    "accounting_kind",
    "request_count",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
    "reasoning_tokens",
    "quota_eq_amount",
    "user_id",
    "access_key_id",
    "project_id",
    "user_primary_department_id",
)
# 为 usage_aggregation 固定 TOKEN_FIELDS 的成员与顺序，后续处理以此集合为边界
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_creation_tokens", "reasoning_tokens")


def _hash(value: object) -> bytes:
    """对维度或过滤条件做排序稳定的 SHA-256 标识。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).digest()


# 冲正必须取负，否则重放聚合会把冲正加成正数。
def _signed(record: UsageRecord | Row[Any], value: int | Decimal | None) -> Decimal:
    """冲正记录取负，保证聚合可逆。"""

    # 调用 Decimal 获取 amount，供后续业务分支继续处理。
    amount = Decimal(str(value or 0))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return -amount if record.accounting_kind == "reversal" else amount


async def _update_watermark(
    session: AsyncSession,
    *,
    enterprise_id: int,
    aggregate_name: str,
    watermark_at: datetime,
    data_fresh_until: datetime,
) -> None:
    """更新该企业和聚合类型的水位；没有既有行时插入初始记录。"""

    # 调用 _hash 获取 identity，供后续业务分支继续处理。
    identity = _hash({})
    # 调用 scalar 获取 row，供后续业务分支继续处理。
    row = await session.scalar(
        select(AggregationWatermark).where(
            AggregationWatermark.enterprise_id == enterprise_id,
            AggregationWatermark.aggregate_name == aggregate_name,
            AggregationWatermark.consumer_name == "domain_background_runtime",
            AggregationWatermark.scope_type == "enterprise",
            AggregationWatermark.scope_key == f"enterprise:{enterprise_id}",
            AggregationWatermark.filter_hash == identity,
        )
    )
    # 根据 row is None 选择对应业务分支。
    if row is None:
        # 首次重建没有水位行，创建完整的企业级 outbox 来源和数据质量元数据。
        session.add(
            AggregationWatermark(
                enterprise_id=enterprise_id,
                scope_type="enterprise",
                scope_key=f"enterprise:{enterprise_id}",
                dimension_hash=identity,
                filter_hash=identity,
                dimensions={},
                aggregate_name=aggregate_name,
                consumer_name="domain_background_runtime",
                source_stream="outbox_events",
                last_event_id=None,
                last_event_occurred_at=None,
                replay_generation=0,
                watermark_at=watermark_at,
                data_fresh_until=data_fresh_until,
                is_stale=False,
                data_quality="exact",
                version=1,
            )
        )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 已有水位只推进版本和新鲜度字段，保留其事件游标与重放代数。
        row.watermark_at = watermark_at
        # 准备 row.data_fresh_until，作为当前流程的中间状态或输出数据。
        row.data_fresh_until = data_fresh_until
        # 准备 row.is_stale，作为当前流程的中间状态或输出数据。
        row.is_stale = False
        # 准备 row.data_quality，作为当前流程的中间状态或输出数据。
        row.data_quality = "exact"
        # 准备 row.version，作为当前流程的中间状态或输出数据。
        row.version += 1


def _usage_measures(records: list[UsageRecord]) -> dict[str, Any]:
    """Summarize statements using the same signed bucket arithmetic as daily projections."""
    # Reuse finalization without loading costs; the caller loads ledger amounts independently.
    total = UsageTotals()
    # 逐轮处理 records，使 _usage_measures 按声明的范围推进
    for record in records:
        # 通过 total.add 维护 _usage_measures 的阶段集合，使后续成员处理基于最新状态
        total.add(record, CostTotals())
    # 经 total.measures 取得 measures，供 _usage_measures 后续步骤使用
    measures = total.measures()
    # 逐轮处理 此处限定的输入，使 _usage_measures 按声明的范围推进
    for name in ("recognized_base_cost", "statement_confirmed_base_cost", "base_currency"):
        # 通过 measures.pop 维护 _usage_measures 的阶段集合，使后续成员处理基于最新状态
        measures.pop(name)
    # 将 measures 交还调用方，作为 _usage_measures 的处理结果
    return measures


@dataclass
class CostTotals:
    """Signed ledger totals retain currency even when its net amount is zero."""

    # A currency conflict prevents publishing an inexpressible single-currency report.
    currency: str | None = None
    # 为 recognized 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    recognized: Decimal = Decimal("0")
    # 为 confirmed 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
    confirmed: Decimal = Decimal("0")

    def add(self, other: CostTotals) -> None:
        """Combine ledger amounts without applying the usage reversal sign again."""
        # Currency presence, rather than nonzero amount, determines compatibility.
        if self.currency is not None and other.currency is not None and self.currency != other.currency:
            # 终止 add 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("actual_cost_base_currency_mismatch")
        # 保存 self.currency 的阶段状态，供 add 后续判断与输出复用
        self.currency = self.currency or other.currency
        # 推进 self.recognized 的累计状态，让后续判定包含本轮处理结果
        self.recognized += other.recognized
        # 推进 self.confirmed 的累计状态，让后续判定包含本轮处理结果
        self.confirmed += other.confirmed

    def measures(self) -> dict[str, Any]:
        """Expose the existing report contract, including negative credits."""
        # Unlike usage quantities, independent ledger totals are never clamped.
        return dict(
            recognized_base_cost=self.recognized,
            statement_confirmed_base_cost=self.confirmed,
            base_currency=self.currency,
        )


async def load_cost_page(session: AsyncSession, *, enterprise_id: int, record_ids: list[int]) -> dict[int, CostTotals]:
    """Load bounded costs using the existing enterprise/usage index."""
    # Internal callers split pages first; empty input needs no query.
    if not record_ids:
        # 将 此分支约定的值 交还调用方，作为 load_cost_page 的处理结果
        return {}
    # 用 FACT_PAGE_SIZE、len、record_ids 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(record_ids) > FACT_PAGE_SIZE:
        # 终止 load_cost_page 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("usage_cost_page_too_large")
    # 经 case 取得 signed，供 load_cost_page 后续步骤使用
    signed = case((UsageCostEntry.direction == "debit", UsageCostEntry.base_amount), else_=-UsageCostEntry.base_amount)
    # Per-fact grouping lets hourly, daily and project totals share each ledger read.
    rows = (
        await session.execute(
            select(
                UsageCostEntry.usage_record_id,
                UsageCostEntry.base_currency,
                func.coalesce(func.sum(signed), 0),
                func.coalesce(
                    func.sum(case((UsageCostEntry.source_statement_item_id.is_not(None), signed), else_=0)), 0
                ),
            )
            .where(UsageCostEntry.enterprise_id == enterprise_id, UsageCostEntry.usage_record_id.in_(record_ids))
            .group_by(UsageCostEntry.usage_record_id, UsageCostEntry.base_currency)
        )
    ).all()
    # 调用 performance.count 完成 load_cost_page 此阶段的边界操作
    performance.count("aggregation.cost_pages")
    # 调用 performance.count 完成 load_cost_page 此阶段的边界操作
    performance.count("aggregation.cost_groups", len(rows))
    # 为 load_cost_page 固定 costs 的成员与顺序，后续处理以此集合为边界
    costs: dict[int, CostTotals] = {}
    # 逐轮处理 rows，使 load_cost_page 按声明的范围推进
    for record_id, currency, recognized, confirmed in rows:
        # Even zero-net additional currencies remain an error.
        costs.setdefault(record_id, CostTotals()).add(
            CostTotals(currency, Decimal(str(recognized)), Decimal(str(confirmed)))
        )
    # 将 costs 交还调用方，作为 load_cost_page 的处理结果
    return costs


async def _cost_measures(session: AsyncSession, records: list[UsageRecord]) -> dict[str, Any]:
    """Share bounded cost queries with frozen statement generation."""
    # Keep explicit ownership even in the Poller, where request tenant context is absent.
    tenants: dict[int, set[int]] = {}
    # 逐轮处理 records，使 _cost_measures 按声明的范围推进
    for record in records:
        # 依据 record.id 区分处理路径，保证 _cost_measures 只执行适用分支
        if record.id is not None:
            # 通过 tenants.setdefault(…).add 维护 _cost_measures 的阶段集合，使后续成员处理基于最新状态
            tenants.setdefault(record.enterprise_id, set()).add(record.id)
    # 经 CostTotals 取得 total，供 _cost_measures 后续步骤使用
    total = CostTotals()
    # 逐轮处理 tenants.items，使 _cost_measures 按声明的范围推进
    for enterprise_id, ids in tenants.items():
        # 经 sorted 取得 ordered，供 _cost_measures 后续步骤使用
        ordered = sorted(ids)
        # 逐轮处理 range、FACT_PAGE_SIZE、len、ordered，使 _cost_measures 按声明的范围推进
        for offset in range(0, len(ordered), FACT_PAGE_SIZE):
            # Deduplicated IDs match SQL IN semantics for callers passing repeated records.
            page = await load_cost_page(
                session, enterprise_id=enterprise_id, record_ids=ordered[offset : offset + FACT_PAGE_SIZE]
            )
            # 逐轮处理 page.values，使 _cost_measures 按声明的范围推进
            for cost in page.values():
                # 通过 total.add 维护 _cost_measures 的阶段集合，使后续成员处理基于最新状态
                total.add(cost)
    # 将 total.measures 交还调用方，作为 _cost_measures 的处理结果
    return total.measures()


async def usage_pages(session: AsyncSession, *, enterprise_id: int, day: date) -> AsyncIterator[list[Row[Any]]]:
    """Read a day by accounted_at/id keyset within the caller's snapshot."""
    # Accounted time, not arrival time or cost entry time, determines report membership.
    start = datetime.combine(day, datetime.min.time())
    # 保存 end 的阶段状态，供 usage_pages 后续判断与输出复用
    end = start + timedelta(days=1)
    # 保存 cursor 的阶段状态，供 usage_pages 后续判断与输出复用
    cursor: tuple[datetime, int] | None = None
    # 逐轮处理 此处限定的输入，使 usage_pages 按声明的范围推进
    while True:
        # 经 select(…).where 取得 statement，供 usage_pages 后续步骤使用
        statement = (
            # Mapped typed columns retain result processors and EnterpriseAware ownership without ORM hydration.
            select(*(getattr(UsageRecord, name) for name in FACT_FIELDS)).where(
                UsageRecord.enterprise_id == enterprise_id,
                UsageRecord.accounted_at >= start,
                UsageRecord.accounted_at < end,
            )
        )
        # Composite cursors handle identical timestamps without OFFSET rescans or duplication.
        if cursor is not None:
            # 经 statement.where 取得 statement，供 usage_pages 后续步骤使用
            statement = statement.where(
                or_(
                    UsageRecord.accounted_at > cursor[0],
                    and_(UsageRecord.accounted_at == cursor[0], UsageRecord.id > cursor[1]),
                )
            )
        # 经 list 取得 rows，供 usage_pages 后续步骤使用
        rows = list(
            (
                await session.execute(
                    statement.order_by(UsageRecord.accounted_at, UsageRecord.id).limit(FACT_PAGE_SIZE)
                )
            ).all()
        )
        # 根据 rows 识别可提前完成的路径，避免继续执行后续步骤
        if not rows:
            # 在 usage_pages 此路径结束处理，避免落入后续不适用的操作
            return
        # 向调用方逐项交付 rows
        yield rows
        # 根据 FACT_PAGE_SIZE、len、rows 识别可提前完成的路径，避免继续执行后续步骤
        if len(rows) < FACT_PAGE_SIZE:
            # 在 usage_pages 此路径结束处理，避免落入后续不适用的操作
            return
        # 为 usage_pages 固定 cursor 的成员与顺序，后续处理以此集合为边界
        cursor = (rows[-1].accounted_at, rows[-1].id)


@dataclass
class UsageTotals:
    """Retain signed quantities until the entire bucket, not merely a page, is complete."""

    # Only additive scalar state crosses pages; raw facts and their ledger maps are released.
    values: dict[str, Decimal] = field(default_factory=dict)
    # 经 field 取得 cost，供 usage_aggregation 后续步骤使用
    cost: CostTotals = field(default_factory=CostTotals)

    def add(self, record: UsageRecord | Row[Any], cost: CostTotals) -> None:
        """Add a usage fact and its already signed ledger contribution."""
        # Usage reversal sign never applies to independent ledger amounts.
        self.add_values(signed_usage_values(record), cost)

    def add_values(self, values: dict[str, Decimal], cost: CostTotals) -> None:
        """Reuse signed quantities while keeping each bucket's running totals independent."""
        # Decimal values are immutable; ledger amounts retain their independently computed signs.
        for name, value in values.items():
            # 保存 self.values[name] 的阶段状态，供 add_values 后续判断与输出复用
            self.values[name] = self.values.get(name, Decimal("0")) + value
        # 通过 self.cost.add 维护 add_values 的阶段集合，使后续成员处理基于最新状态
        self.cost.add(cost)

    def measures(self) -> dict[str, Any]:
        """Produce the original nonnegative usage and signed money fields."""
        # Total tokens clamps after summing raw categories, preserving reversal semantics.
        result: dict[str, Any] = {
            name: max(0, int(self.values.get(name, 0))) for name in ("request_count", *TOKEN_FIELDS)
        }
        # 通过 result.update 维护 measures 的阶段集合，使后续成员处理基于最新状态
        result.update(
            success_count=result["request_count"],
            error_count=0,
            total_tokens=max(0, int(sum(self.values.get(name, Decimal("0")) for name in TOKEN_FIELDS))),
            quota_eq_amount=max(Decimal("0"), self.values.get("quota_eq_amount", Decimal("0"))),
        )
        # 通过 result.update 维护 measures 的阶段集合，使后续成员处理基于最新状态
        result.update(self.cost.measures())
        # 将 result 交还调用方，作为 measures 的处理结果
        return result


@dataclass
class ActiveTotals:
    """Compact activity state including reversal timestamps."""

    # Counts are signed; first/last activity considers every fact as before.
    count: Decimal = Decimal("0")
    # 保存 first 的阶段状态，供 usage_aggregation 后续判断与输出复用
    first: datetime | None = None
    # 保存 last 的阶段状态，供 usage_aggregation 后续判断与输出复用
    last: datetime | None = None

    def add(self, record: UsageRecord | Row[Any], *, signed_count: Decimal | None = None) -> None:
        """Update activity without retaining ORM facts."""
        # Reuse normalized counts without changing the reversal's activity timestamp.
        self.count += _signed(record, record.request_count) if signed_count is None else signed_count
        # 保存 self.first 的阶段状态，供 add 后续判断与输出复用
        self.first = min(self.first, record.accounted_at) if self.first else record.accounted_at
        # 保存 self.last 的阶段状态，供 add 后续判断与输出复用
        self.last = max(self.last, record.accounted_at) if self.last else record.accounted_at


def signed_usage_values(record: UsageRecord | Row[Any]) -> dict[str, Decimal]:
    """Normalize a fact once for daily, hourly, project and active-subject totals."""
    # Clamping still occurs only after a complete bucket, so cross-page reversals remain exact.
    return {
        name: _signed(record, getattr(record, name)) for name in ("request_count", *TOKEN_FIELDS, "quota_eq_amount")
    }


def projection_scope(
    enterprise_id: int, scope_type: str, scope_key: str, dimensions: dict, watermark_at: datetime, end: datetime
) -> dict[str, Any]:
    """Share exact dimension identity and freshness among all usage projections."""
    # A single sample governs the day; open buckets cannot advertise future freshness.
    identity = _hash(dimensions)
    # 将 dict、enterprise_id、scope_type、scope_key、identity 交还调用方，作为 projection_scope 的处理结果
    return dict(
        enterprise_id=enterprise_id,
        scope_type=scope_type,
        scope_key=scope_key,
        dimension_hash=identity,
        filter_hash=identity,
        dimensions=dimensions,
        watermark_at=watermark_at,
        data_fresh_until=min(end, watermark_at),
        is_stale=False,
        data_quality="exact",
        version=1,
    )


async def _add_posted_costs(
    session: AsyncSession,
    enterprise_id: int,
    start: datetime,
    daily: UsageTotals,
    hourly: dict[datetime, UsageTotals],
    projects: dict[tuple[int, int], UsageTotals],
) -> None:
    """Group by the posting hour. Join to usage solely for the originating project and department."""
    entry, fact = UsageCostEntry, UsageRecord
    signed = case((entry.direction == "debit", entry.base_amount), else_=-entry.base_amount)
    keys = (extract("hour", entry.occurred_at), fact.project_id, fact.user_primary_department_id, entry.base_currency)
    statement = (
        select(*keys, func.sum(signed), func.sum(case((entry.source_statement_item_id.is_not(None), signed), else_=0)))
        .select_from(entry)
        .outerjoin(fact, and_(fact.enterprise_id == entry.enterprise_id, fact.id == entry.usage_record_id))
        .where(
            entry.enterprise_id == enterprise_id,
            entry.occurred_at >= start,
            entry.occurred_at < start + timedelta(days=1),
        )
        .group_by(*keys)
    )
    groups = (await session.execute(statement)).all()
    performance.count("aggregation.cost_groups", len(groups))
    for hour, project, department, currency, net, confirmed in groups:
        cost = CostTotals(currency, Decimal(str(net)), Decimal(str(confirmed)))
        daily.cost.add(cost)
        bucket = start.replace(hour=int(hour))
        if bucket in hourly:
            hourly[bucket].cost.add(cost)
        if project is not None and department is not None:
            projects.setdefault((project, department), UsageTotals()).cost.add(cost)


@performance.timed("aggregation.day")
async def rebuild_usage_day(
    session: AsyncSession, *, enterprise_id: int, day: date, hours: set[datetime], watermark_at: datetime
) -> None:
    """Rebuild affected hours and the whole day from one paged fact traversal."""
    # Memory is one fact/cost page plus O(output dimensions), never O(all daily facts).
    performance.count("aggregation.days")
    # 调用 performance.count 完成 rebuild_usage_day 此阶段的边界操作
    performance.count("aggregation.hours", len(hours))
    # 经 UsageTotals 取得 daily，供 rebuild_usage_day 后续步骤使用
    daily = UsageTotals()
    # 按此处筛选与映射规则准备 hourly，限定后续处理的数据范围
    hourly = {hour: UsageTotals() for hour in hours}
    # 为 rebuild_usage_day 固定 projects 的成员与顺序，后续处理以此集合为边界
    projects: dict[tuple[int, int], UsageTotals] = {}
    # 为 rebuild_usage_day 固定 subjects 的成员与顺序，后续处理以此集合为边界
    subjects: dict[tuple[str, int], ActiveTotals] = {}
    # 保存 day_end 的阶段状态，供 rebuild_usage_day 后续判断与输出复用
    day_end = datetime.combine(day, datetime.min.time()) + timedelta(days=1)
    # 逐轮处理 usage_pages、session、enterprise_id、day，使 rebuild_usage_day 按声明的范围推进
    async for records in usage_pages(session, enterprise_id=enterprise_id, day=day):
        # Count attempted reads even if a later currency/integrity failure rolls back the caller's transaction.
        performance.count("aggregation.fact_pages")
        # 调用 performance.count 完成 rebuild_usage_day 此阶段的边界操作
        performance.count("aggregation.facts", len(records))
        # 异步调用完成后保留 costs，供 rebuild_usage_day 后续步骤使用
        for record in records:
            cost = CostTotals()
            # 经 signed_usage_values 取得 values，供 rebuild_usage_day 后续步骤使用
            values = signed_usage_values(record)
            # 调用 daily.add_values 完成 rebuild_usage_day 此阶段的边界操作
            daily.add_values(values, cost)
            # 经 record.accounted_at.replace 取得 hour，供 rebuild_usage_day 后续步骤使用
            hour = record.accounted_at.replace(minute=0, second=0, microsecond=0)
            # 依据 hour、hourly 区分处理路径，保证 rebuild_usage_day 只执行适用分支
            if hour in hourly:
                # 调用 hourly[索引].add_values 完成 rebuild_usage_day 此阶段的边界操作
                hourly[hour].add_values(values, cost)
            # 依据 record.project_id 区分处理路径，保证 rebuild_usage_day 只执行适用分支
            if record.project_id is not None:
                # 调用 projects.setdefault(…).add_values 完成 rebuild_usage_day 此阶段的边界操作
                projects.setdefault((record.project_id, record.user_primary_department_id), UsageTotals()).add_values(
                    values, cost
                )
            # 逐轮处理 record.user_id、record.access_key_id，使 rebuild_usage_day 按声明的范围推进
            for kind, subject_id in (("user", record.user_id), ("access_key", record.access_key_id)):
                # 通过 subjects.setdefault(…).add 维护 rebuild_usage_day 的阶段集合，使后续成员处理基于最新状态
                subjects.setdefault((kind, subject_id), ActiveTotals()).add(
                    record, signed_count=values["request_count"]
                )
        # A buffered fact page may complete without an I/O suspension; let Poller lease renewal/cancellation run.
        await asyncio.sleep(0)
    # Validation precedes replacement; any failure still rolls back the caller's entire transaction.
    # Late entries can have no corresponding fact in the selected day, including enterprise control postings.
    await _add_posted_costs(session, enterprise_id, day_end - timedelta(days=1), daily, hourly, projects)
    for model in (UsageDaily, ActiveSubjectDaily, ProjectDepartmentDaily):
        # 经 delete(…).where 取得 statement，供 rebuild_usage_day 后续步骤使用
        statement = delete(model).where(model.enterprise_id == enterprise_id, model.bucket_date == day)
        # 依据 model、UsageDaily 区分处理路径，保证 rebuild_usage_day 只执行适用分支
        if model is UsageDaily:
            # 经 statement.where 取得 statement，供 rebuild_usage_day 后续步骤使用
            statement = statement.where(UsageDaily.scope_type == "enterprise")
        # 等待 session.execute 完成 rebuild_usage_day 此阶段的边界操作
        await session.execute(statement)
    # 逐轮处理 sorted、hourly.items，使 rebuild_usage_day 按声明的范围推进
    for hour, total in sorted(hourly.items()):
        # 等待 session.execute 完成 rebuild_usage_day 此阶段的边界操作
        await session.execute(
            delete(UsageHourly).where(
                UsageHourly.enterprise_id == enterprise_id,
                UsageHourly.bucket_start == hour,
                UsageHourly.scope_type == "enterprise",
            )
        )
        # 保存 end 的阶段状态，供 rebuild_usage_day 后续判断与输出复用
        end = hour + timedelta(hours=1)
        # 通过 session.add 维护 rebuild_usage_day 的阶段集合，使后续成员处理基于最新状态
        session.add(
            UsageHourly(
                **projection_scope(
                    enterprise_id, "enterprise", f"enterprise:{enterprise_id}", {"unit": "QUOTA_EQ"}, watermark_at, end
                ),
                bucket_start=hour,
                bucket_end=end,
                **total.measures(),
            )
        )
        # Keep the same final affected hour and per-hour watermark version advancement.
        await _update_watermark(
            session,
            enterprise_id=enterprise_id,
            aggregate_name="usage",
            watermark_at=watermark_at,
            data_fresh_until=min(end, watermark_at),
        )
    # 通过 session.add 维护 rebuild_usage_day 的阶段集合，使后续成员处理基于最新状态
    session.add(
        UsageDaily(
            **projection_scope(
                enterprise_id, "enterprise", f"enterprise:{enterprise_id}", {"unit": "QUOTA_EQ"}, watermark_at, day_end
            ),
            bucket_date=day,
            **daily.measures(),
        )
    )
    # Persist existing hourly/daily ORM work before bounded Core writes; the caller still owns one transaction.
    await session.flush()
    # 等待 _insert_projection_rows 完成 rebuild_usage_day 此阶段的边界操作
    await _insert_projection_rows(
        session,
        cast(Table, ProjectDepartmentDaily.__table__),
        (
            dict(
                **projection_scope(
                    enterprise_id,
                    "project",
                    str(project_id),
                    {"project_id": project_id, "department_id": department_id, "unit": "QUOTA_EQ"},
                    watermark_at,
                    day_end,
                ),
                project_id=project_id,
                department_id=department_id,
                bucket_date=day,
                **total.measures(),
            )
            for (project_id, department_id), total in projects.items()
        ),
    )
    # Generated IDs are unobserved; one multi-value INSERT replaces one ORM INSERT per active subject.
    await _insert_projection_rows(
        session,
        cast(Table, ActiveSubjectDaily.__table__),
        (
            dict(
                **projection_scope(
                    enterprise_id, kind, str(subject_id), {f"{kind}_id": subject_id}, watermark_at, day_end
                ),
                bucket_date=day,
                subject_type=kind,
                subject_key=str(subject_id),
                request_count=int(active.count),
                first_activity_at=active.first,
                last_activity_at=active.last,
            )
            for (kind, subject_id), active in subjects.items()
            if active.count > 0
        ),
    )


async def _insert_projection_rows(session: AsyncSession, table: Table, rows: Iterable[dict[str, Any]]) -> None:
    """Write unobserved projection identities in bounded batches within the existing transaction."""
    # Core keeps SQLAlchemy's defaults/type processors while avoiding ORM identity hydration and generated-ID retrieval.
    statement = insert(table)
    # 为 _insert_projection_rows 固定 batch 的成员与顺序，后续处理以此集合为边界
    batch: list[dict[str, Any]] = []
    # 逐轮处理 rows，使 _insert_projection_rows 按声明的范围推进
    for row in rows:
        # Keep memory bounded independently of the tenant's historical subject count.
        batch.append(row)
        # 依据 FACT_PAGE_SIZE、len、batch 区分处理路径，保证 _insert_projection_rows 只执行适用分支
        if len(batch) == FACT_PAGE_SIZE:
            # 等待 session.execute 完成 _insert_projection_rows 此阶段的边界操作
            await session.execute(statement, batch)
            # 通过 batch.clear 维护 _insert_projection_rows 的阶段集合，使后续成员处理基于最新状态
            batch.clear()
    # Never issue an empty INSERT and never commit partially rebuilt output.
    if batch:
        # 等待 session.execute 完成 _insert_projection_rows 此阶段的边界操作
        await session.execute(statement, batch)


async def rebuild_usage_buckets(
    session: AsyncSession, buckets: Iterable[tuple[int, datetime]], *, watermark_at: datetime
) -> None:
    """Merge only tenant/day keys and release each day's state before the next."""
    # The bounded outbox batch bounds this schedule; late facts retain their accounted dates.
    days: dict[tuple[int, date], set[datetime]] = {}
    # 逐轮处理 buckets，使 rebuild_usage_buckets 按声明的范围推进
    for enterprise_id, hour in buckets:
        # 通过 days.setdefault(…).add 维护 rebuild_usage_buckets 的阶段集合，使后续成员处理基于最新状态
        days.setdefault((enterprise_id, hour.date()), set()).add(hour)
    # 逐轮处理 sorted、days.items，使 rebuild_usage_buckets 按声明的范围推进
    for (enterprise_id, day), hours in sorted(days.items()):
        # 等待 rebuild_usage_day 完成 rebuild_usage_buckets 此阶段的边界操作
        await rebuild_usage_day(session, enterprise_id=enterprise_id, day=day, hours=hours, watermark_at=watermark_at)
        # Pending output from previous days must not accumulate in the outer transaction's session.
        await session.flush()
