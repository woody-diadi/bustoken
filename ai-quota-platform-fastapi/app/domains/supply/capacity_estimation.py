"""Estimate subscription capacity from native quota observations and settled QUOTA-EQ."""

# Observations are informational; this module never writes reservations, prices, or balances.
from datetime import datetime

# 装配 Decimal, localcontext 依赖，使 capacity_estimation 使用标准接口完成其职责
from decimal import Decimal, localcontext

# 装配 Any, Literal 依赖，使 capacity_estimation 使用标准接口完成其职责
from typing import Any, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, model_validator

# 依赖 pydantic_core 的正式接口处理输入结构和字段约束
from pydantic_core import PydanticCustomError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import and_, case, func, or_, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import aliased

from app.core.response import _current_language

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import SubscriptionBillingCycle

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.domains.supply.capacity_models，避免在本模块复制其规则
from app.domains.supply.capacity_models import SubscriptionCapacityCycle, SubscriptionCapacityEstimate

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaWindow, ProviderAccount, ProviderQuotaSource

# Validation shares the API language context so configuration failures stay readable.
from app.domains.usage_visibility import net_usage

# 复用共享边界 app.i18n，避免在本模块复制其规则
from app.i18n import get_message

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime, utc_now


class CapacityEstimationConfig(BaseModel):
    """Select the package resource in the existing account quota drawer."""

    # Reject obsolete estimation parameters and short rolling-window substitutes for package totals.
    model_config = ConfigDict(extra="forbid")
    # 保存 enabled 的阶段状态，供 capacity_estimation 后续判断与输出复用
    enabled: bool = False
    # 保存 window_type 的阶段状态，供 capacity_estimation 后续判断与输出复用
    window_type: Literal["weekly", "monthly", "balance"] | None = None
    # 经 Field 取得 native_resource_code，供 capacity_estimation 后续步骤使用
    native_resource_code: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_.:-]{0,127}$")

    @model_validator(mode="after")
    def resource_required(self) -> "CapacityEstimationConfig":
        """An enabled sampler must identify one supplier-reported package resource."""
        # An explicit identity prevents silently switching from monthly totals to a short limit.
        if self.enabled and (self.window_type is None or self.native_resource_code is None):
            # 终止 resource_required 此条失败路径，将异常交给调用方决定后续处理
            raise PydanticCustomError(
                "capacity_resource_required",
                get_message("CAPACITY_RESOURCE_REQUIRED", lang=_current_language.get(None)),
            )
        # 将 self 交还调用方，作为 resource_required 的处理结果
        return self


class CapacityEstimationUpdate(CapacityEstimationConfig):
    """Account-version guarded update from the existing quota drawer."""

    # Configuration edits must not overwrite a concurrent account or resource change.
    version: int = Field(gt=0)


def consumed_band(total: Decimal, remaining: Decimal) -> int:
    """Return the highest crossed band, using strict intermediate boundaries."""
    # Validate native observations instead of inventing totals from utilization percentages.
    if not total.is_finite() or not remaining.is_finite() or total <= 0 or not 0 <= remaining <= total:
        # 终止 consumed_band 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("capacity_native_observation_invalid")
    # 保存 consumed 的阶段状态，供 consumed_band 后续判断与输出复用
    consumed = total - remaining
    # An exhausted resource finalizes the fourth band; other triggers require exceeding the boundary.
    if remaining == 0:
        # 将 此分支约定的值 交还调用方，作为 consumed_band 的处理结果
        return 100
    # 逐轮处理 此处限定的输入，使 consumed_band 按声明的范围推进
    for band in (75, 50, 25):
        # 根据 consumed、total、band 识别可提前完成的路径，避免继续执行后续步骤
        if consumed * 100 > total * band:
            # 将 band 交还调用方，作为 consumed_band 的处理结果
            return band
    # 将 此分支约定的值 交还调用方，作为 consumed_band 的处理结果
    return 0


def projected_capacity(quota_eq: Decimal, native_consumed: Decimal, total: Decimal) -> Decimal:
    """Extrapolate observed charged QUOTA-EQ over the supplier's full package."""
    # High precision and one final rounding avoid compounding per-observation decimal errors.
    if (
        not all(value.is_finite() for value in (quota_eq, native_consumed, total))
        or quota_eq < 0
        or native_consumed <= 0
        or total <= 0
    ):
        # 终止 projected_capacity 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("capacity_sample_invalid")
    # 把资源使用限定在 localcontext() 内，退出时交还上下文管理器收尾
    with localcontext() as context:
        # 保存 context.prec 的阶段状态，供 projected_capacity 后续判断与输出复用
        context.prec = 64
        # 为 result 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
        result = (quota_eq * total / native_consumed).quantize(Decimal("0.000000000001"))
    # 估算失真不得导致原始额度观测整笔回滚；结果必须满足持久层金额范围。
    if max(result, quota_eq) >= Decimal("1000000000000"):
        # 终止 projected_capacity 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("capacity_sample_out_of_range")
    # 将 result 交还调用方，作为 projected_capacity 的处理结果
    return result


def _sample_statement(cycle: SubscriptionCapacityCycle, through: datetime) -> Any:
    """Aggregate effective charged facts and detect unsettled attempts in the same sample."""
    # Corrections replace the original fact; a reversal and its original must never both count.
    reversal = aliased(UsageRecord)
    # 经 select(…).where(…).exists 取得 reversed_fact，供 _sample_statement 后续步骤使用
    reversed_fact = (
        select(reversal.id)
        .where(
            reversal.enterprise_id == UsageRecord.enterprise_id,
            reversal.reversal_of_id == UsageRecord.id,
            reversal.accounting_kind == "reversal",
        )
        .exists()
    )
    # 经 and_ 取得 effective，供 _sample_statement 后续步骤使用
    effective = and_(
        UsageRecord.enterprise_id == ProviderAttempt.enterprise_id,
        UsageRecord.provider_attempt_id == ProviderAttempt.id,
        UsageRecord.provider_account_id == ProviderAttempt.account_id,
        UsageRecord.account_scope_key == ProviderAttempt.account_scope_key,
        UsageRecord.accounting_kind.in_(("usage", "replacement")),
        ~reversed_fact,
    )
    # Unknown or estimated consumption cannot finalize an observation that requires complete usage.
    pending = or_(
        ProviderAttempt.status.in_(("prepared", "dispatching", "unknown_usage")),
        and_(ProviderAttempt.may_have_consumed.is_(True), UsageRecord.id.is_(None)),
        UsageRecord.usage_quality == "estimated",
    )
    # 将 select(…).select_from(…).outerjoin(…).where、ProviderA… 交还调用方，作为 _sample_statement 的处理结果
    return (
        select(
            func.coalesce(func.sum(net_usage(UsageRecord.quota_eq_amount)), 0).label("quota_eq"),
            func.coalesce(func.sum(case((pending, 1), else_=0)), 0).label("pending"),
            func.max(UsageRecord.id).label("cutoff_id"),
            func.count(UsageRecord.id).label("usage_count"),
        )
        .select_from(ProviderAttempt)
        .outerjoin(UsageRecord, effective)
        .where(
            ProviderAttempt.enterprise_id == cycle.enterprise_id,
            ProviderAttempt.account_id == cycle.account_id,
            ProviderAttempt.account_scope_key == f"enterprise:{cycle.enterprise_id}",
            ProviderAttempt.dispatch_started_at >= cycle.baseline_observed_at,
            ProviderAttempt.dispatch_started_at < through,
        )
    )


async def _finalize_cycle(db: AsyncSession, cycle: SubscriptionCapacityCycle, now: datetime) -> None:
    """Finish pending bands using their original observation cutoff after usage settles."""
    # Account locking serializes this worker with polling and configuration changes.
    estimates = (
        await db.scalars(
            select(SubscriptionCapacityEstimate)
            .where(
                SubscriptionCapacityEstimate.cycle_id == cycle.id,
                SubscriptionCapacityEstimate.enterprise_id == cycle.enterprise_id,
                SubscriptionCapacityEstimate.status == "pending",
            )
            .order_by(SubscriptionCapacityEstimate.threshold_percent)
            .with_for_update()
        )
    ).all()
    # 逐轮处理 estimates，使 _finalize_cycle 按声明的范围推进
    for estimate in estimates:
        # 经 Await.one 取得 sample，供 _finalize_cycle 后续步骤使用
        sample = (await db.execute(_sample_statement(cycle, estimate.observed_at))).one()
        # 经 int 取得 estimate.pending_attempts，供 _finalize_cycle 后续步骤使用
        estimate.pending_attempts = int(sample.pending)
        # Fair polling advances the retry timestamp even when the same attempts remain unresolved.
        estimate.updated_at = db_datetime(now)
        # Keep the band reserved durably while in-flight requests or reconciliation remain unresolved.
        if estimate.pending_attempts:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # Supplier consumption without any matching platform usage cannot support a numeric estimate.
        if not sample.usage_count:
            # 为 _finalize_cycle 固定 (estimate.status, estimate.finalized_at) 的成员与顺序，后续处理以此集合为边界
            estimate.status, estimate.finalized_at = "insufficient", db_datetime(now)
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 极小原生样本可能放大为不可存储的数字；保留观测但不输出误导性容量。
        try:
            # 经 projected_capacity 取得 projected，供 _finalize_cycle 后续步骤使用
            projected = projected_capacity(
                Decimal(sample.quota_eq), Decimal(estimate.sample_native), Decimal(cycle.total_native)
            )
        # 捕获此处列出的异常，按该分支的规则处理失败
        except ValueError:
            # 为 _finalize_cycle 固定 (estimate.status, estimate.finalized_at) 的成员与顺序，后续处理以此集合为边界
            estimate.status, estimate.finalized_at = "insufficient", db_datetime(now)
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 为 estimate.sample_quota_eq 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
        estimate.sample_quota_eq = Decimal(sample.quota_eq)
        # 保存 estimate.estimated_total_quota_eq 的阶段状态，供 _finalize_cycle 后续判断与输出复用
        estimate.estimated_total_quota_eq = projected
        # 保存 estimate.usage_cutoff_id 的阶段状态，供 _finalize_cycle 后续判断与输出复用
        estimate.usage_cutoff_id = sample.cutoff_id
        # 经 db_datetime 取得 estimate.finalized_at，供 _finalize_cycle 后续步骤使用
        estimate.finalized_at = db_datetime(now)
        # 保存 estimate.status 的阶段状态，供 _finalize_cycle 后续判断与输出复用
        estimate.status = "ready"


def _valid_window(window: AccountQuotaWindow | None) -> bool:
    """Require both raw total and raw remaining from a usable upstream observation."""
    # Partial payloads are allowed only when this selected resource still supplies both quantities.
    if window is None or window.quality not in {"exact", "partial"} or not window.unit:
        # 将 此分支约定的值 交还调用方，作为 _valid_window 的处理结果
        return False
    # 根据 window.status 识别可提前完成的路径，避免继续执行后续步骤
    if window.status not in {"available", "warning", "exhausted"}:
        # 将 此分支约定的值 交还调用方，作为 _valid_window 的处理结果
        return False
    # 根据 window.limit_value、window.remaining_value 识别可提前完成的路径，避免继续执行后续步骤
    if window.limit_value is None or window.remaining_value is None:
        # 将 此分支约定的值 交还调用方，作为 _valid_window 的处理结果
        return False
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 consumed_band 完成 _valid_window 此阶段的边界操作
        consumed_band(Decimal(window.limit_value), Decimal(window.remaining_value))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (TypeError, ValueError):
        # 将 此分支约定的值 交还调用方，作为 _valid_window 的处理结果
        return False
    # 将 此分支约定的值 交还调用方，作为 _valid_window 的处理结果
    return True


def _same_sample(
    cycle: SubscriptionCapacityCycle, window: AccountQuotaWindow, source: ProviderQuotaSource, subscription_id: int
) -> bool:
    """Detect reset, top-up, changed package, source or resource before combining samples."""
    # A rising remaining balance is a new baseline even if the supplier leaves reset_at unchanged.
    assert window.limit_value is not None and window.remaining_value is not None
    # 将 cycle.subscription_cycle_id、subscription_id、cycle.sou… 交还调用方，作为 _same_sample 的处理结果
    return (
        cycle.subscription_cycle_id == subscription_id
        and cycle.source_id == source.id
        and cycle.source_version == source.version
        and cycle.window_type == window.window_type
        and cycle.native_resource_code == window.native_resource_code
        and cycle.unit == window.unit
        and cycle.reset_at == window.reset_at
        and Decimal(cycle.total_native) == Decimal(window.limit_value)
        and Decimal(window.remaining_value) <= Decimal(cycle.last_remaining)
    )


async def observe_subscription_capacity(
    db: AsyncSession,
    account: ProviderAccount,
    source: ProviderQuotaSource,
    *,
    observation_id: int,
    observed_at: datetime,
    applied_keys: set[tuple[str, str]],
) -> None:
    """Consume a successfully persisted observation while the caller owns the account lock."""
    # Disabled and system-scoped accounts add no queries to the common quota polling path.
    config = dict(account.capacity_estimation_config or {})
    # 根据 account.subscription_product_id、account.enterprise_id、account.sc… 识别可提前完成的路径，避免继续执行后续步骤
    if (
        not config.get("enabled")
        or account.subscription_product_id is None
        or account.enterprise_id is None
        or account.scope_key != f"enterprise:{account.enterprise_id}"
    ):
        # 在 observe_subscription_capacity 此路径结束处理，避免落入后续不适用的操作
        return
    # 为 observe_subscription_capacity 固定 key 的成员与顺序，后续处理以此集合为边界
    key = (config["window_type"], config["native_resource_code"])
    # Replays, stale observations and missing resources cannot advance a band or establish a baseline.
    if key not in applied_keys or account.quota_source_id != source.id:
        # 在 observe_subscription_capacity 此路径结束处理，避免落入后续不适用的操作
        return
    # 异步调用完成后保留 window，供 observe_subscription_capacity 后续步骤使用
    window = await db.scalar(
        select(AccountQuotaWindow).where(
            AccountQuotaWindow.scope_key == account.scope_key,
            AccountQuotaWindow.account_id == account.id,
            AccountQuotaWindow.window_type == key[0],
            AccountQuotaWindow.native_resource_code == key[1],
        )
    )
    # 根据 _valid_window、window 识别可提前完成的路径，避免继续执行后续步骤
    if not _valid_window(window):
        # 在 observe_subscription_capacity 此路径结束处理，避免落入后续不适用的操作
        return
    # 核对 window、window.limit_value、window.remaining_value 满足 observe_subscription_capacity 的预期契约
    assert window is not None and window.limit_value is not None and window.remaining_value is not None
    # 经 db_datetime 取得 at，供 observe_subscription_capacity 后续步骤使用
    at = db_datetime(observed_at)
    # A resource observation must belong to exactly one materialized ordinary subscription period.
    subscriptions = (
        await db.scalars(
            select(SubscriptionBillingCycle.id).where(
                SubscriptionBillingCycle.enterprise_id == account.enterprise_id,
                SubscriptionBillingCycle.provider_account_id == account.id,
                SubscriptionBillingCycle.period_start <= at,
                SubscriptionBillingCycle.period_end > at,
            )
        )
    ).all()
    # 根据 window.observed_at、at、len、subscriptions 识别可提前完成的路径，避免继续执行后续步骤
    if len(subscriptions) != 1 or window.observed_at != at:
        # 在 observe_subscription_capacity 此路径结束处理，避免落入后续不适用的操作
        return
    # 异步调用完成后保留 cycle，供 observe_subscription_capacity 后续步骤使用
    cycle = await db.scalar(
        select(SubscriptionCapacityCycle)
        .where(
            SubscriptionCapacityCycle.enterprise_id == account.enterprise_id,
            SubscriptionCapacityCycle.account_id == account.id,
            SubscriptionCapacityCycle.status.in_(("active", "completed")),
        )
        .order_by(SubscriptionCapacityCycle.id.desc())
        .limit(1)
        .with_for_update()
    )
    # Late deliveries cannot undo a completed sample or manufacture a new cycle.
    if cycle is not None and at <= cycle.last_observed_at:
        # 在 observe_subscription_capacity 此路径结束处理，避免落入后续不适用的操作
        return
    # 依据 cycle、_same_sample、window、source、subscriptions 区分处理路径，保证 observe_subscription_capacity 只执行适用分支
    if cycle is None or not _same_sample(cycle, window, source, subscriptions[0]):
        # 依据 cycle 区分处理路径，保证 observe_subscription_capacity 只执行适用分支
        if cycle is not None:
            # 保存 cycle.status 的阶段状态，供 observe_subscription_capacity 后续判断与输出复用
            cycle.status = "replaced"
        # 经 _new_cycle 取得 cycle，供 observe_subscription_capacity 后续步骤使用
        cycle = _new_cycle(account, source, window, subscriptions[0], observation_id)
        # 通过 db.add 维护 observe_subscription_capacity 的阶段集合，使后续成员处理基于最新状态
        db.add(cycle)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 在 observe_subscription_capacity 此路径结束处理，避免落入后续不适用的操作
        return
    # One observation may cross several bands: only its actual highest band produces a result.
    _advance_cycle(db, cycle, window, observation_id)
    # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
    await db.flush()
    # 等待 _finalize_cycle 完成 observe_subscription_capacity 此阶段的边界操作
    await _finalize_cycle(db, cycle, utc_now())


def _new_cycle(
    account: ProviderAccount,
    source: ProviderQuotaSource,
    window: AccountQuotaWindow,
    subscription_id: int,
    observation_id: int,
) -> SubscriptionCapacityCycle:
    """Establish an observed baseline without charging or guessing pre-adoption usage."""
    # Existing consumption is excluded; later estimates use only the change since this observation.
    assert window.limit_value is not None and window.remaining_value is not None
    # 为 _new_cycle 固定 (total, remaining) 的成员与顺序，后续处理以此集合为边界
    total, remaining = Decimal(window.limit_value), Decimal(window.remaining_value)
    # 将 SubscriptionCapacityCycle、account.enterprise_id、accou… 交还调用方，作为 _new_cycle 的处理结果
    return SubscriptionCapacityCycle(
        enterprise_id=account.enterprise_id,
        account_id=account.id,
        subscription_cycle_id=subscription_id,
        source_id=source.id,
        source_version=source.version,
        window_type=window.window_type,
        native_resource_code=window.native_resource_code,
        unit=window.unit,
        reset_at=window.reset_at,
        baseline_observation_id=observation_id,
        baseline_observed_at=window.observed_at,
        baseline_remaining=remaining,
        total_native=total,
        last_remaining=remaining,
        last_observed_at=window.observed_at,
        highest_band=consumed_band(total, remaining),
        status="completed" if remaining == 0 else "active",
    )


def _advance_cycle(
    db: AsyncSession, cycle: SubscriptionCapacityCycle, window: AccountQuotaWindow, observation_id: int
) -> None:
    """Persist at most one new estimate per observed band crossing."""
    # Native consumption and charged usage share this baseline and immutable observation endpoint.
    assert window.remaining_value is not None
    # 为 _advance_cycle 固定 (total, remaining) 的成员与顺序，后续处理以此集合为边界
    total, remaining = Decimal(cycle.total_native), Decimal(window.remaining_value)
    # 经 consumed_band 取得 band，供 _advance_cycle 后续步骤使用
    band = consumed_band(total, remaining)
    # 保存 sample_native 的阶段状态，供 _advance_cycle 后续判断与输出复用
    sample_native = Decimal(cycle.baseline_remaining) - remaining
    # 依据 band、cycle.highest_band、sample_native 区分处理路径，保证 _advance_cycle 只执行适用分支
    if band > cycle.highest_band and sample_native > 0:
        # 把资源使用限定在 localcontext() 内，退出时交还上下文管理器收尾
        with localcontext() as context:
            # 保存 context.prec 的阶段状态，供 _advance_cycle 后续判断与输出复用
            context.prec = 64
            # 为 fraction 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
            fraction = ((total - remaining) / total).quantize(Decimal("0.000000000001"))
        # 通过 db.add 维护 _advance_cycle 的阶段集合，使后续成员处理基于最新状态
        db.add(
            SubscriptionCapacityEstimate(
                enterprise_id=cycle.enterprise_id,
                cycle_id=cycle.id,
                threshold_percent=band,
                observation_id=observation_id,
                observed_at=window.observed_at,
                consumed_fraction=fraction,
                sample_native=sample_native,
                status="pending",
                pending_attempts=0,
            )
        )
        # 保存 cycle.highest_band 的阶段状态，供 _advance_cycle 后续判断与输出复用
        cycle.highest_band = band
    # Exhaustion does not imply completed accounting; the pending estimate retains that distinction.
    cycle.last_remaining, cycle.last_observed_at = remaining, window.observed_at
    # 依据 remaining 区分处理路径，保证 _advance_cycle 只执行适用分支
    if remaining == 0:
        # 保存 cycle.status 的阶段状态，供 _advance_cycle 后续判断与输出复用
        cycle.status = "completed"


async def capacity_detail(db: AsyncSession, account: ProviderAccount) -> dict[str, Any]:
    """Return configuration and recent results together for the existing account drawer."""

    # Public serialization must not lazy-load expired ORM timestamps in an async session.
    def public(row: Any) -> dict[str, Any]:
        # 将 column.key、loaded_column_value、row、row.__table__.colu… 交还调用方，作为 public 的处理结果
        return {column.key: loaded_column_value(row, column.key) for column in row.__table__.columns}

    # Limit history by cycles, then include all four potential observations in each selected cycle.
    cycles = (
        await db.scalars(
            select(SubscriptionCapacityCycle)
            .where(
                SubscriptionCapacityCycle.enterprise_id == account.enterprise_id,
                SubscriptionCapacityCycle.account_id == account.id,
            )
            .order_by(SubscriptionCapacityCycle.id.desc())
            .limit(6)
        )
    ).all()
    # 保存 estimates 的阶段状态，供 capacity_detail 后续判断与输出复用
    estimates = (
        (
            await db.scalars(
                select(SubscriptionCapacityEstimate)
                .where(
                    SubscriptionCapacityEstimate.enterprise_id == account.enterprise_id,
                    SubscriptionCapacityEstimate.cycle_id.in_([cycle.id for cycle in cycles]),
                )
                .order_by(SubscriptionCapacityEstimate.threshold_percent)
            )
        ).all()
        if cycles
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else []
    )
    # 将 dict、account.capacity_estimation_config、cycle、cycles、… 交还调用方，作为 capacity_detail 的处理结果
    return {
        "config": dict(account.capacity_estimation_config or {"enabled": False}),
        "cycles": [
            {**public(cycle), "estimates": [public(row) for row in estimates if row.cycle_id == cycle.id]}
            for cycle in cycles
        ],
    }


async def finalize_pending_capacities(session_factory: Any, *, limit: int = 50) -> int:
    """Finish pending bands even when an exhausted account has no new quota observation."""
    # Discovery does not hold locks; each account is rechecked in its own short transaction.
    async with session_factory() as db:
        # 按查询约定提取 targets，让后续逻辑区分空结果和实际记录
        targets = (
            await db.execute(
                select(SubscriptionCapacityCycle.enterprise_id, SubscriptionCapacityCycle.account_id)
                .join(
                    SubscriptionCapacityEstimate, SubscriptionCapacityEstimate.cycle_id == SubscriptionCapacityCycle.id
                )
                .where(SubscriptionCapacityEstimate.status == "pending")
                .group_by(SubscriptionCapacityCycle.enterprise_id, SubscriptionCapacityCycle.account_id)
                .order_by(func.min(SubscriptionCapacityEstimate.updated_at), SubscriptionCapacityCycle.account_id)
                .limit(limit)
            )
        ).all()
    # 逐轮处理 targets，使 finalize_pending_capacities 按声明的范围推进
    for enterprise_id, account_id in targets:
        # 将数据库操作限定在 session_factory(), db.begin() 的生命周期内，由上下文完成退出处理
        async with session_factory() as db, db.begin():
            # Match polling's account-before-cycle lock order to serialize duplicate worker passes.
            account = await db.scalar(
                select(ProviderAccount)
                .where(
                    ProviderAccount.id == account_id,
                    ProviderAccount.enterprise_id == enterprise_id,
                )
                .with_for_update()
            )
            # 依据 account 区分处理路径，保证 finalize_pending_capacities 只执行适用分支
            if account is None:
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 按查询约定提取 cycles，让后续逻辑区分空结果和实际记录
            cycles = (
                await db.scalars(
                    select(SubscriptionCapacityCycle).where(
                        SubscriptionCapacityCycle.enterprise_id == enterprise_id,
                        SubscriptionCapacityCycle.account_id == account_id,
                        SubscriptionCapacityCycle.id.in_(
                            select(SubscriptionCapacityEstimate.cycle_id).where(
                                SubscriptionCapacityEstimate.status == "pending"
                            )
                        ),
                    )
                )
            ).all()
            # 逐轮处理 cycles，使 finalize_pending_capacities 按声明的范围推进
            for cycle in cycles:
                # 等待 _finalize_cycle 完成 finalize_pending_capacities 此阶段的边界操作
                await _finalize_cycle(db, cycle, utc_now())
    # 将 len、targets 交还调用方，作为 finalize_pending_capacities 的处理结果
    return len(targets)
