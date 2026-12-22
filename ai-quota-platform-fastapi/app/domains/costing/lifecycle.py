"""SQL-backed materialization for subscription billing and recognition periods.

订阅计费周期与成本确认期间的 SQL 物化实现。

在短事务中幂等生成 billing cycle / cost period，并把宽限期到期的单元置为 ready。
"""

# 模块说明：实现 lifecycle 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Sequence 依赖，使 lifecycle 使用标准接口完成其职责
from collections.abc import Sequence

# 装配 UTC, datetime, timedelta 依赖，使 lifecycle 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 lifecycle 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import log_item_result

# 复用共享边界 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import RecognitionPeriod, SubscriptionRecognitionSchedule

# 复用共享边界 app.domains.costing.background，避免在本模块复制其规则
from app.domains.costing.background import SubscriptionScheduleDefinition

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import BillingCycleBoundary, CostingError, round_money

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    ProviderAccountCostVersion,
    SubscriptionBillingCycle,
    SubscriptionCostPeriod,
)

# 复用共享边界 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import SqlAlchemyCostingRepository

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.supply.subscription_models，避免在本模块复制其规则
from app.domains.supply.subscription_models import ProviderSubscriptionProductVersion

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as _db_time


# 业务意图：规范为 aware UTC。
def _utc_time(value: datetime) -> datetime:
    """规范为 aware UTC。"""
    # 读取历史 naive 时间时按既定 UTC 语义补回 tzinfo。
    if value.tzinfo is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC)


# 业务意图：Validate the immutable product terms copied into an ordinary subscription cycle.
async def _validate_subscription_cost_terms(
    session: AsyncSession,
    version: ProviderAccountCostVersion,
) -> None:
    """Validate the immutable product terms copied into an ordinary subscription cycle."""

    # 调用 get 获取 product_version，供后续业务分支继续处理。
    assert version.subscription_product_version_id is not None
    # 异步调用完成后保留 product_version，供 _validate_subscription_cost_terms 后续步骤使用
    product_version = await session.get(
        ProviderSubscriptionProductVersion,
        int(version.subscription_product_version_id),
    )
    # 新 cycle 必须绑定同企业、已发布/退役且 checksum 完整的订阅产品版本。
    if (
        product_version is None
        or product_version.enterprise_id != version.enterprise_id
        or product_version.status not in {"published", "retired"}
        or product_version.checksum is None
        or Decimal(product_version.subscription_amount) != Decimal(version.subscription_fee_amount or 0)
        or product_version.payment_currency != version.settlement_currency
        or product_version.billing_interval != version.billing_interval
        or int(product_version.billing_interval_count) != int(version.billing_interval_count or 0)
        or product_version.custom_billing_rrule != version.custom_billing_rrule
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("subscription_product_cost_version_mismatch")


# Financial cycles use procurement terms; request prices remain admission snapshots.
async def materialize_subscription_cycle(
    session: AsyncSession,
    version: ProviderAccountCostVersion,
    boundary: BillingCycleBoundary,
    *,
    late_arrival_grace: timedelta,
) -> SubscriptionBillingCycle | None:
    """Materialize one cost-version-owned cycle in the caller's transaction."""

    # 根据 version.subscription_product_version_id is None 选择对应业务分支。
    if version.subscription_product_version_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("subscription_product_version_missing")
    # 调用 scalar 获取 exists，供后续业务分支继续处理。
    exists = await session.scalar(
        select(SubscriptionBillingCycle.id).where(
            SubscriptionBillingCycle.cost_version_id == version.id,
            SubscriptionBillingCycle.period_start == _db_time(boundary.period_start),
            SubscriptionBillingCycle.period_end == _db_time(boundary.period_end),
        )
    )
    # 根据 exists is not None 选择对应业务分支。
    if exists is not None:
        # 同一 cost version 和边界幂等；已有周期由调用方继续处理，不重复插入。
        return None
    # 调用 get 获取 enterprise，供后续业务分支继续处理。
    enterprise = await session.get(Enterprise, int(version.enterprise_id))
    # 根据 enterprise is None 选择对应业务分支。
    if enterprise is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("enterprise_not_found")
    # 根据 not enterprise.is_active 选择对应业务分支。
    if not enterprise.is_active:
        # 停用企业不再物化新周期，保留历史已生成单元。
        return None
    # 根据 version.subscription_fee_amount is None or version.settlement_currency is None 选择对应业务分支。
    if version.subscription_fee_amount is None or version.settlement_currency is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("subscription_cost_version_incomplete")
    # 调用 _validate_subscription_cost_terms 获取 governance_binding，供后续业务分支继续处理。
    # Reject commercial drift before freezing the financial cycle's original-currency cost.
    await _validate_subscription_cost_terms(session, version)
    # Enterprise accounting FX is separate from the shared request-charge conversion policy.
    repository = SqlAlchemyCostingRepository(session)
    # 调用 resolve_fx 获取 fx，供后续业务分支继续处理。
    fx = await repository.resolve_fx(
        enterprise_id=int(version.enterprise_id),
        settlement_currency=version.settlement_currency,
        base_currency=enterprise.base_currency,
        at=boundary.period_start,
    )
    # 调用 Decimal 获取 fee，供后续业务分支继续处理。
    fee = Decimal(version.subscription_fee_amount)
    # 调用 round_money 获取 base_fee，供后续业务分支继续处理。
    base_fee = round_money(fee * fx.rate, int(enterprise.cost_rounding_scale))
    # 调用 SubscriptionBillingCycle 获取 cycle，供后续业务分支继续处理。
    cycle = SubscriptionBillingCycle(
        enterprise_id=int(version.enterprise_id),
        provider_account_id=int(version.provider_account_id),
        cost_version_id=int(version.id),
        subscription_product_version_id=int(version.subscription_product_version_id),
        cycle_no=boundary.cycle_no,
        period_start=_db_time(boundary.period_start),
        period_end=_db_time(boundary.period_end),
        original_fee_amount=fee,
        original_fee_currency=version.settlement_currency,
        fx_rate_version_id=fx.rate_version_id,
        fx_rate_to_base=fx.rate,
        base_currency=enterprise.base_currency,
        base_fee_amount=base_fee,
        total_usage_quota_eq=Decimal("0"),
        allocated_base_cost=Decimal("0"),
        idle_base_cost=base_fee,
        status="open",
        late_arrival_grace_until=_db_time(boundary.period_end + late_arrival_grace),
        unresolved_attempt_count_at_close=0,
        allocation_formula_version="subscription-allocation-v1",
        rounding_mode=enterprise.cost_rounding_mode,
        rounding_scale=int(enterprise.cost_rounding_scale),
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    session.add(cycle)
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 根据 version.recognition_method == 'calendar_month_straight_line' 选择对应业务分支。
    if version.recognition_method == "calendar_month_straight_line":
        # 仅 calendar_month 识别法同步生成 cost periods，其余识别法由专用流程补齐。
        base_periods = SubscriptionRecognitionSchedule.calendar_months(
            period_start=boundary.period_start,
            period_end=boundary.period_end,
            timezone_name=str(version.billing_timezone),
            base_fee_amount=base_fee,
            rounding_scale=int(enterprise.cost_rounding_scale),
        )
        # 调用 calendar_months 获取 settlement_periods，供后续业务分支继续处理。
        settlement_periods = SubscriptionRecognitionSchedule.calendar_months(
            period_start=boundary.period_start,
            period_end=boundary.period_end,
            timezone_name=str(version.billing_timezone),
            base_fee_amount=fee,
            rounding_scale=int(enterprise.cost_rounding_scale),
        )
        # 遍历 zip(base_periods, settlement_periods, strict=True)，逐项执行当前集合的处理逻辑。
        for base_part, settlement_part in zip(base_periods, settlement_periods, strict=True):
            # base 与 settlement 两套金额按相同 period_no 对齐，分别保存原币和本位币口径。
            session.add(
                SubscriptionCostPeriod(
                    enterprise_id=int(version.enterprise_id),
                    subscription_cycle_id=int(cycle.id),
                    period_no=base_part.period_no,
                    cost_version_id=int(version.id),
                    period_start=_db_time(base_part.period_start),
                    period_end=_db_time(base_part.period_end),
                    recognition_settlement_amount=settlement_part.recognition_base_amount,
                    settlement_currency=version.settlement_currency,
                    fx_rate_version_id=fx.rate_version_id,
                    fx_rate_to_base=fx.rate,
                    recognition_base_amount=base_part.recognition_base_amount,
                    recognition_calculation_snapshot=dict(base_part.calculation_snapshot),
                    allocation_formula_version="subscription-allocation-v1",
                    total_usage_quota_eq=Decimal("0"),
                    allocated_base_cost=Decimal("0"),
                    idle_base_cost=base_part.recognition_base_amount,
                    status="open",
                    late_arrival_grace_until=_db_time(base_part.period_end + late_arrival_grace),
                    unresolved_attempt_count_at_close=0,
                )
            )
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await session.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return cycle


# 业务意图：Materialize subscription units idempotently in short transactions.
class SqlAlchemySubscriptionLifecycle:
    """
    Materialize subscription units idempotently in short transactions.

    在短事务中幂等物化订阅单元。
    """

    # 业务意图：保存 session 工厂与晚到宽限期。
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        late_arrival_grace_seconds: int,
    ) -> None:
        """保存 session 工厂与晚到宽限期。"""
        # 根据 late_arrival_grace_seconds < 0 选择对应业务分支。
        if late_arrival_grace_seconds < 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("late_arrival_grace_seconds must not be negative")
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 调用 timedelta 获取 self._grace，供后续业务分支继续处理。
        self._grace = timedelta(seconds=late_arrival_grace_seconds)

    # 业务意图：扫描 active 订阅成本版本，推算下一 cycle 锚点。
    async def due_schedules(self, *, through: datetime) -> tuple[SubscriptionScheduleDefinition, ...]:
        """扫描 active 订阅成本版本，推算下一 cycle 锚点。"""
        # 调用 _db_time 获取 limit，供后续业务分支继续处理。
        limit = _db_time(through)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session:
            # 调用 all 获取 rows，供后续业务分支继续处理。
            rows = (
                (
                    await session.execute(
                        select(ProviderAccountCostVersion)
                        .join(Enterprise, Enterprise.id == ProviderAccountCostVersion.enterprise_id)
                        .where(
                            ProviderAccountCostVersion.cost_mode == "subscription",
                            ProviderAccountCostVersion.status == "active",
                            ProviderAccountCostVersion.subscription_product_version_id.is_not(None),
                            ProviderAccountCostVersion.billing_cycle_anchor_at < limit,
                            Enterprise.is_active.is_(True),
                        )
                        .order_by(ProviderAccountCostVersion.id)
                    )
                )
                .scalars()
                .all()
            )
            # 准备 schedules，作为当前流程的中间状态或输出数据。
            schedules: list[SubscriptionScheduleDefinition] = []
            # 遍历 rows，逐项执行当前集合的处理逻辑。
            for version in rows:
                # 以最后一个周期 end 作为下次锚点；首次物化则使用版本自身 anchor。
                last_end, last_no = (
                    await session.execute(
                        select(
                            func.max(SubscriptionBillingCycle.period_end),
                            func.max(SubscriptionBillingCycle.cycle_no),
                        ).where(SubscriptionBillingCycle.cost_version_id == version.id)
                    )
                ).one()
                # 准备 anchor，作为当前流程的中间状态或输出数据。
                anchor = last_end or version.billing_cycle_anchor_at
                # 根据 anchor is None or anchor >= limit or (version.effective_to is not None and anchor… 选择对应业务分支。
                if (
                    anchor is None
                    or anchor >= limit
                    or (version.effective_to is not None and anchor >= version.effective_to)
                ):
                    # 已追到 horizon 或版本有效期末的版本本轮无需生成周期。
                    continue
                # 调用 append 完成当前阶段的外部交互或状态处理。
                schedules.append(
                    SubscriptionScheduleDefinition(
                        cost_version_id=int(version.id),
                        anchor_at=_utc_time(anchor),
                        timezone_name=str(version.billing_timezone),
                        billing_interval=str(version.billing_interval),
                        interval_count=int(version.billing_interval_count or 1),
                        custom_billing_rrule=version.custom_billing_rrule,
                        next_cycle_no=int(last_no or 0) + 1,
                    )
                )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return tuple(schedules)

    # 业务意图：幂等写入 billing cycle；calendar_month 方法时同步切 cost period。
    async def append_cycles(
        self,
        schedule: SubscriptionScheduleDefinition,
        cycles: tuple[BillingCycleBoundary, ...],
    ) -> int:
        """
        幂等写入 billing cycle；calendar_month 方法时同步切 cost period。

        汇率取 period_start 时点；base_fee = settlement_fee × FX 后按企业 scale 量化。
        """
        # 准备 created，作为当前流程的中间状态或输出数据。
        created = 0
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 调用 scalar_one_or_none 获取 version，供后续业务分支继续处理。
            version = (
                await session.execute(
                    select(ProviderAccountCostVersion)
                    .where(ProviderAccountCostVersion.id == schedule.cost_version_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            # 根据 version is None or version.status != 'active' or version.cost_mode != 'subscripti… 选择对应业务分支。
            if version is None or version.status != "active" or version.cost_mode != "subscription":
                # 版本失效或成本模式变化时不再追加周期，返回本批零新增。
                log_item_result(
                    "skipped",
                    entity="subscription_schedule",
                    identifiers={"cost_version_id": schedule.cost_version_id},
                    reason_code="cost_version_no_longer_active",
                    routine=True,
                )
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return 0
            # 遍历 cycles，逐项执行当前集合的处理逻辑。
            for boundary in cycles:
                # 只物化落在版本有效区间内的边界，边界外候选保留给后续版本。
                if boundary.period_start < _utc_time(version.effective_from) or (
                    version.effective_to is not None and boundary.period_start >= _utc_time(version.effective_to)
                ):
                    # 根据当前条件调整循环控制流。
                    continue
                # 调用 materialize_subscription_cycle 获取 cycle，供后续业务分支继续处理。
                cycle = await materialize_subscription_cycle(
                    session,
                    version,
                    boundary,
                    late_arrival_grace=self._grace,
                )
                # 调用 int 获取 created，供后续业务分支继续处理。
                created += int(cycle is not None)
            # 根据 created 选择对应业务分支。
            if created:
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                await session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return created

    # 业务意图：宽限期到期的 open cycle/period 置 ready（skip_locked）。
    async def mark_finished_cycles_ready(self, *, at: datetime) -> int:
        """宽限期到期的 open cycle/period 置 ready（skip_locked）。"""
        # 调用 _db_time 获取 now，供后续业务分支继续处理。
        now = _db_time(at)
        # 准备 changed，作为当前流程的中间状态或输出数据。
        changed = 0
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 调用 all 获取 governed_cycles，供后续业务分支继续处理。
            cycles = (
                (
                    await session.execute(
                        select(SubscriptionBillingCycle)
                        .join(
                            ProviderAccountCostVersion,
                            ProviderAccountCostVersion.id == SubscriptionBillingCycle.cost_version_id,
                        )
                        .where(
                            SubscriptionBillingCycle.status == "open",
                            SubscriptionBillingCycle.late_arrival_grace_until <= now,
                            ProviderAccountCostVersion.recognition_method == "billing_cycle",
                        )
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )
            # 调用 all 获取 periods，供后续业务分支继续处理。
            periods = (
                (
                    await session.execute(
                        select(SubscriptionCostPeriod)
                        .where(
                            SubscriptionCostPeriod.status == "open",
                            SubscriptionCostPeriod.late_arrival_grace_until <= now,
                        )
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )
            # 遍历 (*cycles, *periods)，逐项执行当前集合的处理逻辑。
            units: list[SubscriptionBillingCycle | SubscriptionCostPeriod] = [*cycles, *periods]
            # 逐轮处理 units，使 mark_finished_cycles_ready 按声明的范围推进
            for unit in units:
                # billing cycle 与 cost period 共用 ready 状态，供关账服务领取。
                unit.status = "ready"
                # 准备 unit.version，作为当前流程的中间状态或输出数据。
                unit.version += 1
                # 准备 changed，作为当前流程的中间状态或输出数据。
                changed += 1
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return changed

    # 业务意图：Validate and persist an approved custom recognition schedule.
    async def ingest_custom_schedule(
        self,
        cycle_id: int,
        periods: Sequence[RecognitionPeriod],
        *,
        approval_source: str,
        approved_by_user_id: int,
    ) -> int:
        """
        Validate and persist an approved custom recognition schedule.

        校验并落库审批后的自定义确认期间；审批人/来源冻结进快照以便重放审计。

        This is intentionally an internal lifecycle operation rather than a
        public API.  The approval identity/source are frozen into every period
        snapshot so an import is auditable and deterministic on replay.
        """

        # 调用 strip 获取 source，供后续业务分支继续处理。
        source = approval_source.strip()
        # 自定义期间必须带有可追溯审批来源和正整数审批人。
        if cycle_id <= 0 or approved_by_user_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("custom_cost_period_approval_invalid")
        # 根据 not source or len(source) > 255 选择对应业务分支。
        if not source or len(source) > 255:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("custom_cost_period_approval_source_invalid")
        # 调用 tuple 获取 ordered，供后续业务分支继续处理。
        ordered = tuple(sorted(periods, key=lambda item: item.period_no))
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session, session.begin():
            # 调用 scalar_one_or_none 获取 cycle，供后续业务分支继续处理。
            cycle = (
                await session.execute(
                    select(SubscriptionBillingCycle).where(SubscriptionBillingCycle.id == cycle_id).with_for_update()
                )
            ).scalar_one_or_none()
            # 锁住 cycle 后再校验版本、状态和期间范围，避免并发关账覆盖自定义计划。
            if cycle is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("subscription_cycle_not_found")
            # 调用 get 获取 version，供后续业务分支继续处理。
            version = await session.get(ProviderAccountCostVersion, int(cycle.cost_version_id))
            # 根据 version is None or version.recognition_method != 'custom_cost_period' 选择对应业务分支。
            if version is None or version.recognition_method != "custom_cost_period":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("custom_cost_period_not_enabled")
            # 根据 cycle.status != 'open' 选择对应业务分支。
            if cycle.status != "open":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("custom_cost_period_cycle_not_open")
            # 调用 _utc_time 获取 cycle_start，供后续业务分支继续处理。
            cycle_start = _utc_time(cycle.period_start)
            # 调用 _utc_time 获取 cycle_end，供后续业务分支继续处理。
            cycle_end = _utc_time(cycle.period_end)
            # 调用 validate_custom 完成当前阶段的外部交互或状态处理。
            SubscriptionRecognitionSchedule.validate_custom(
                ordered,
                cycle_start=cycle_start,
                cycle_end=cycle_end,
                base_fee_amount=Decimal(cycle.base_fee_amount),
            )
            # 调用 all 获取 existing，供后续业务分支继续处理。
            existing = (
                (
                    await session.execute(
                        select(SubscriptionCostPeriod)
                        .where(SubscriptionCostPeriod.subscription_cycle_id == cycle_id)
                        .order_by(SubscriptionCostPeriod.period_no)
                    )
                )
                .scalars()
                .all()
            )
            # 根据 existing 选择对应业务分支。
            if existing:
                # 已有期间仅允许与本次 payload 完全一致的幂等重放。
                same = len(existing) == len(ordered) and all(
                    int(row.period_no) == part.period_no
                    and _utc_time(row.period_start) == part.period_start
                    and _utc_time(row.period_end) == part.period_end
                    and Decimal(row.recognition_base_amount) == part.recognition_base_amount
                    and (row.recognition_calculation_snapshot or {}).get("approval_source") == source
                    and (row.recognition_calculation_snapshot or {}).get("approved_by_user_id") == approved_by_user_id
                    for row, part in zip(existing, ordered, strict=True)
                )
                # 根据 same 选择对应业务分支。
                if same:
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return 0
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("custom_cost_period_schedule_conflict")

            # 调用 Decimal 获取 base_total，供后续业务分支继续处理。
            base_total = Decimal(cycle.base_fee_amount)
            # 调用 Decimal 获取 settlement_total，供后续业务分支继续处理。
            settlement_total = Decimal(cycle.original_fee_amount)
            # 调用 Decimal 获取 allocated_settlement，供后续业务分支继续处理。
            allocated_settlement = Decimal("0")
            # 遍历 enumerate(ordered)，逐项执行当前集合的处理逻辑。
            # 自定义期间写入沿用周期已确认的汇率版本，不制造缺失版本。
            assert cycle.fx_rate_version_id is not None
            # 逐轮处理 enumerate、ordered，使 ingest_custom_schedule 按声明的范围推进
            for index, part in enumerate(ordered):
                # 最后一段吸收舍入尾差；其他段按 base recognition 比例分摊原币金额。
                if index == len(ordered) - 1:
                    # 准备 settlement_amount，作为当前流程的中间状态或输出数据。
                    settlement_amount = settlement_total - allocated_settlement
                # 根据 base_total == 0 选择对应业务分支。
                elif base_total == 0:
                    # 调用 Decimal 获取 settlement_amount，供后续业务分支继续处理。
                    settlement_amount = Decimal("0")
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 调用 round_money 获取 settlement_amount，供后续业务分支继续处理。
                    settlement_amount = round_money(
                        settlement_total * part.recognition_base_amount / base_total,
                        int(cycle.rounding_scale),
                    )
                    # 准备 allocated_settlement，作为当前流程的中间状态或输出数据。
                    allocated_settlement += settlement_amount
                # 调用 dict 获取 snapshot，供后续业务分支继续处理。
                snapshot = dict(part.calculation_snapshot)
                # 调用 update 完成当前阶段的外部交互或状态处理。
                snapshot.update(
                    {
                        "method": "custom_cost_period",
                        "approval_source": source,
                        "approved_by_user_id": approved_by_user_id,
                    }
                )
                # 调用 add 完成当前阶段的外部交互或状态处理。
                session.add(
                    SubscriptionCostPeriod(
                        enterprise_id=int(cycle.enterprise_id),
                        subscription_cycle_id=int(cycle.id),
                        period_no=part.period_no,
                        cost_version_id=int(cycle.cost_version_id),
                        period_start=_db_time(part.period_start),
                        period_end=_db_time(part.period_end),
                        recognition_settlement_amount=settlement_amount,
                        settlement_currency=cycle.original_fee_currency,
                        fx_rate_version_id=int(cycle.fx_rate_version_id),
                        fx_rate_to_base=Decimal(cycle.fx_rate_to_base),
                        recognition_base_amount=part.recognition_base_amount,
                        recognition_calculation_snapshot=snapshot,
                        allocation_formula_version=cycle.allocation_formula_version,
                        total_usage_quota_eq=Decimal("0"),
                        allocated_base_cost=Decimal("0"),
                        idle_base_cost=part.recognition_base_amount,
                        status="open",
                        late_arrival_grace_until=_db_time(part.period_end + self._grace),
                        unresolved_attempt_count_at_close=0,
                    )
                )
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await session.flush()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return len(ordered)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["SqlAlchemySubscriptionLifecycle", "materialize_subscription_cycle"]
