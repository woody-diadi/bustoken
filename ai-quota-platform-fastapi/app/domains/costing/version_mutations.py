"""Transactional mutations for provider-account cost versions.

供应商账户成本版本的事务内写操作。调用方负责最终 commit/rollback，便于与账号、
凭证、配额源和号池配置组成单一原子事务。
"""

# 模块说明：实现 version_mutations 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 version_mutations 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 UTC, datetime 依赖，使 version_mutations 使用标准接口完成其职责
from datetime import UTC, datetime
from decimal import Decimal

# 装配 Any 依赖，使 version_mutations 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt
from app.domains.costing.application import SubscriptionBillingSchedule
from app.domains.costing.contracts import CostingError, decimal_value

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    ProviderAccountCostRateLine,
    ProviderAccountCostVersion,
    SubscriptionBillingCycle,
    SubscriptionCostPeriod,
)

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.capacity_models import SubscriptionCapacityCycle
from app.domains.supply.models import ProviderAccount
from app.domains.supply.provider_catalog import ProviderModel
from app.domains.supply.subscription_models import ProviderSubscriptionProductVersion


# 调用 frozenset 获取 _PERIODIC_COST_COMPONENTS，供后续业务分支继续处理。
_PERIODIC_COST_COMPONENTS = frozenset({"server", "gpu", "network", "operations", "other"})


# 业务意图：Validate local/fixed recurring cost components without changing governance mode.
def _periodic_cost_breakdown(
    payload: Mapping[str, Any],
    *,
    mode: str,
) -> dict[str, str] | None:
    """Validate local/fixed recurring cost components without changing governance mode."""
    # 调用 get 获取 raw，供后续业务分支继续处理。
    raw = payload.get("periodic_cost_breakdown")
    # 根据 raw is None 选择对应业务分支。
    if raw is None:
        # 订阅细分成本是可选补充字段，未提供时保留数据库 NULL 而不是伪造零项。
        return None
    # 根据 mode != 'subscription' or not isinstance(raw, Mapping) or (not raw) 选择对应业务分支。
    if mode != "subscription" or not isinstance(raw, Mapping) or not raw:
        # 该结构只属于订阅模式，且必须是非空映射，避免把 PAYG 配置误当固定成本。
        raise CostingError("periodic_cost_breakdown_invalid")
    # 调用 sorted 获取 unknown，供后续业务分支继续处理。
    unknown = sorted(set(raw) - _PERIODIC_COST_COMPONENTS)
    # 根据 unknown 选择对应业务分支。
    if unknown:
        # 组件集合受控，防止任意键进入审计快照后无法被统一解释。
        raise CostingError("periodic_cost_component_invalid")
    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized = {
        str(name): format(
            decimal_value(value, f"periodic_cost_breakdown.{name}"),
            "f",
        )
        for name, value in raw.items()
    }
    # 根据 any((decimal_value(value, name) < 0 for name, value in normalized.items())) 选择对应业务分支。
    if any(decimal_value(value, name) < 0 for name, value in normalized.items()):
        # 细分项只允许非负金额，退款/冲正应走独立分录而不是改变成本构成定义。
        raise CostingError("periodic_cost_component_negative")
    # 调用 get 获取 raw_fee，供后续业务分支继续处理。
    raw_fee = payload.get("subscription_fee_amount")
    # 根据 raw_fee is None 选择对应业务分支。
    if raw_fee is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("periodic_cost_breakdown_invalid")
    # 调用 decimal_value 获取 fee，供后续业务分支继续处理。
    fee = decimal_value(raw_fee, "subscription_fee_amount")
    # 根据 sum((decimal_value(value, name) for name, value in normalized.items())) != fee 选择对应业务分支。
    if sum((decimal_value(value, name) for name, value in normalized.items())) != fee:
        # 细分合计必须与订阅费精确闭合，避免总额与审计明细各自漂移。
        raise CostingError("periodic_cost_breakdown_total_mismatch")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：Parse an input timestamp and normalize it to naive UTC.
def _database_datetime(
    value: Any,
    field_name: str,
    *,
    required: bool = True,
) -> datetime | None:
    """Parse an input timestamp and normalize it to naive UTC."""
    # 根据 value is None and (not required) 选择对应业务分支。
    if value is None and not required:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 数据库使用 naive UTC；先解析调用方输入，再统一时区后去除 tzinfo。
    try:
        # 准备 parsed，作为当前流程的中间状态或输出数据。
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (TypeError, ValueError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError(
            "invalid_request",
            f"{field_name} must be ISO datetime",
            status_code=400,
        ) from exc
    # 根据 parsed.tzinfo is None 选择对应业务分支。
    if parsed.tzinfo is None:
        # 调用 replace 获取 parsed，供后续业务分支继续处理。
        parsed = parsed.replace(tzinfo=UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return parsed.astimezone(UTC).replace(tzinfo=None)


# 业务意图：Ensure the payload and account belong to the transaction enterprise.
def _validate_enterprise_scope(
    account: ProviderAccount,
    enterprise_id: int,
    payload: Mapping[str, Any],
) -> None:
    """Ensure the payload and account belong to the transaction enterprise."""
    # 调用 get 获取 requested_enterprise_id，供后续业务分支继续处理。
    requested_enterprise_id = payload.get("enterprise_id")
    # 根据 requested_enterprise_id is not None and int(requested_enterprise_id) != enterpris… 选择对应业务分支。
    if requested_enterprise_id is not None and int(requested_enterprise_id) != enterprise_id:
        # 管理员显式传入的企业必须与事务作用域一致，避免请求体覆盖路由已确定的租户。
        raise CostingError("costing_enterprise_forbidden", status_code=403)
    # 根据 account.scope != 'enterprise' or account.enterprise_id != enterprise_id 选择对应业务分支。
    if account.scope != "enterprise" or account.enterprise_id != enterprise_id:
        # 只有企业级供应商账户允许挂载企业成本合同；共享账户不能进入该台账。
        raise CostingError("enterprise_provider_account_required")


# 业务意图：Create and flush a draft cost version without committing.
async def create_cost_version_draft(
    db: AsyncSession,
    *,
    account: ProviderAccount,
    enterprise_id: int,
    payload: Mapping[str, Any],
    created_by_user_id: int,
) -> ProviderAccountCostVersion:
    """Create and flush a draft cost version without committing."""
    # 调用 _validate_enterprise_scope 完成当前阶段的外部交互或状态处理。
    _validate_enterprise_scope(account, enterprise_id, payload)
    # 调用 str 获取 mode，供后续业务分支继续处理。
    mode = str(payload.get("cost_mode"))
    # 根据 mode == 'zero_cost' 选择对应业务分支。
    if mode == "zero_cost":
        # 企业账户的零成本由治理/产品路径管理，成本合同入口不接受旁路覆盖。
        raise CostingError("enterprise_zero_cost_forbidden")
    # 调用 _periodic_cost_breakdown 获取 periodic_cost_breakdown，供后续业务分支继续处理。
    periodic_cost_breakdown = _periodic_cost_breakdown(payload, mode=mode)
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no = (
        await db.execute(
            select(func.coalesce(func.max(ProviderAccountCostVersion.version_no), 0)).where(
                ProviderAccountCostVersion.provider_account_id == account.id
            )
        )
    ).scalar_one() + 1
    # 版本号只在供应商账户内递增，便于沿账户历史定位，不与企业其他账户混用序列。
    version = ProviderAccountCostVersion(
        enterprise_id=enterprise_id,
        provider_account_id=account.id,
        subscription_product_version_id=payload.get("subscription_product_version_id"),
        version_no=version_no,
        cost_mode=mode,
        pricing_strategy=payload.get("pricing_strategy"),
        settlement_currency=payload.get("settlement_currency"),
        effective_from=_database_datetime(payload.get("effective_from"), "effective_from"),
        effective_to=_database_datetime(
            payload.get("effective_to"),
            "effective_to",
            required=False,
        ),
        status="draft",
        formula_version=str(payload.get("formula_version") or "cost-formula-v1"),
        minimum_charge=payload.get("minimum_charge", "0"),
        subscription_fee_amount=payload.get("subscription_fee_amount"),
        billing_interval=payload.get("billing_interval"),
        billing_interval_count=payload.get("billing_interval_count"),
        billing_cycle_anchor_at=_database_datetime(
            payload.get("billing_cycle_anchor_at"),
            "billing_cycle_anchor_at",
            required=False,
        ),
        billing_timezone=payload.get("billing_timezone"),
        custom_billing_rrule=payload.get("custom_billing_rrule"),
        recognition_method=payload.get("recognition_method"),
        recognition_proration_basis=payload.get("recognition_proration_basis"),
        periodic_cost_breakdown=periodic_cost_breakdown,
        created_by_user_id=created_by_user_id,
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(version)
    # 这里只 flush 以拿到主键并参与外层原子事务，commit/rollback 由调用方统一负责。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return version


# 业务意图：Create and flush one dimension rate line without committing.
async def create_cost_rate_line(
    db: AsyncSession,
    *,
    version: ProviderAccountCostVersion,
    enterprise_id: int,
    payload: Mapping[str, Any],
) -> ProviderAccountCostRateLine:
    """Create and flush one dimension rate line without committing."""
    # 调用 get 获取 requested_enterprise_id，供后续业务分支继续处理。
    requested_enterprise_id = payload.get("enterprise_id")
    # 根据 requested_enterprise_id is not None and int(requested_enterprise_id) != enterpris… 选择对应业务分支。
    if requested_enterprise_id is not None and int(requested_enterprise_id) != enterprise_id:
        # 子资源不能通过请求体切换企业作用域。
        raise CostingError("costing_enterprise_forbidden", status_code=403)
    # 根据 version.enterprise_id != enterprise_id or version.status != 'draft' or version.pr… 选择对应业务分支。
    if (
        version.enterprise_id != enterprise_id
        or version.status != "draft"
        or version.pricing_strategy != "dimension_rates"
    ):
        # 费率行只允许追加到当前企业的草稿维度版本，发布后合同保持不可变。
        raise CostingError("draft_dimension_cost_version_required")
    # 调用 ProviderAccountCostRateLine 获取 line，供后续业务分支继续处理。
    line = ProviderAccountCostRateLine(
        enterprise_id=enterprise_id,
        cost_version_id=version.id,
        provider_model_id=payload.get("provider_model_id"),
        service_tier=str(payload.get("service_tier") or "standard"),
        usage_dimension=str(payload["usage_dimension"]),
        quantity_unit=str(payload["quantity_unit"]),
        unit_size=decimal_value(payload["unit_size"], "unit_size", positive=True),
        settlement_unit_rate=decimal_value(
            payload["settlement_unit_rate"],
            "settlement_unit_rate",
        ),
        band_start_quantity=payload.get("band_start_quantity"),
        band_end_quantity=payload.get("band_end_quantity"),
    )
    # 调用 add 完成当前阶段的外部交互或状态处理。
    db.add(line)
    version.version = int(version.version or 1) + 1
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return line


# 业务意图：Validate and activate a draft cost version without committing.
def _check_billing_boundary(version: ProviderAccountCostVersion, cut: datetime) -> None:
    """A subscription may only end at a real local-calendar boundary."""
    anchor = version.billing_cycle_anchor_at
    if not anchor or not version.billing_interval or not version.billing_timezone:
        raise CostingError("subscription_billing_boundary_unavailable")
    try:
        cycles = SubscriptionBillingSchedule.generate(
            anchor_at=anchor.replace(tzinfo=UTC),
            through=cut.replace(tzinfo=UTC),
            timezone_name=version.billing_timezone,
            billing_interval=version.billing_interval,
            interval_count=int(version.billing_interval_count or 1),
            custom_billing_rrule=version.custom_billing_rrule,
        )
    except (KeyError, ValueError, OverflowError) as exc:
        raise CostingError("subscription_billing_boundary_unavailable") from exc
    if not cycles or cycles[-1].period_end != cut.replace(tzinfo=UTC):
        raise CostingError("subscription_cost_change_requires_billing_boundary")


async def _validate_cost_terms(db: AsyncSession, account: ProviderAccount, version: ProviderAccountCostVersion) -> None:
    if version.cost_mode == "subscription":
        product = (
            await db.execute(
                select(ProviderSubscriptionProductVersion)
                .where(
                    ProviderSubscriptionProductVersion.id == version.subscription_product_version_id,
                    ProviderSubscriptionProductVersion.enterprise_id == account.enterprise_id,
                    ProviderSubscriptionProductVersion.scope_key == account.scope_key,
                    ProviderSubscriptionProductVersion.provider_id == account.provider_id,
                    ProviderSubscriptionProductVersion.status == "published",
                )
                .with_for_update(read=True)
            )
        ).scalar_one_or_none()
        if (
            product is None
            or product.subscription_amount != version.subscription_fee_amount
            or product.payment_currency != version.settlement_currency
            or product.billing_interval != version.billing_interval
            or product.billing_interval_count != version.billing_interval_count
            or product.custom_billing_rrule != version.custom_billing_rrule
            or version.billing_cycle_anchor_at != version.effective_from
        ):
            raise CostingError("subscription_cost_product_mismatch")
        if version.effective_to is not None:
            _check_billing_boundary(version, version.effective_to)
        return
    if version.cost_mode != "payg" or version.pricing_strategy not in {"dimension_rates", "statement_only"}:
        raise CostingError("provider_cost_version_invalid")
    if version.pricing_strategy == "statement_only":
        return
    line = ProviderAccountCostRateLine
    rates = (
        (
            await db.execute(
                select(line)
                .where(line.cost_version_id == version.id, line.enterprise_id == version.enterprise_id)
                .order_by(line.provider_model_key, line.service_tier, line.usage_dimension, line.band_start_key)
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    if not rates:
        raise CostingError("provider_cost_rate_lines_missing")
    model_ids = {row.provider_model_id for row in rates if row.provider_model_id is not None}
    if model_ids:
        owned = (
            (
                await db.execute(
                    select(ProviderModel.id).where(
                        ProviderModel.id.in_(model_ids), ProviderModel.provider_id == account.provider_id
                    )
                )
            )
            .scalars()
            .all()
        )
        if set(owned) != model_ids:
            raise CostingError("provider_cost_rate_model_mismatch")
    ends: dict[tuple[int | None, str, str], Decimal | None] = {}
    for row in rates:
        key = row.provider_model_id, row.service_tier, row.usage_dimension
        start = row.band_start_quantity or Decimal(0)
        if (
            row.unit_size <= 0
            or row.settlement_unit_rate < 0
            or start != ends.get(key, Decimal(0))
            or (row.band_end_quantity is not None and row.band_end_quantity <= start)
        ):
            raise CostingError("provider_cost_rate_band_invalid")
        ends[key] = row.band_end_quantity


async def _clear_unused_projections(
    db: AsyncSession,
    version: ProviderAccountCostVersion,
    cut: datetime,
) -> None:
    """Only supersede open future projections without usage, closing work or capacity."""
    cycle = SubscriptionBillingCycle
    cycles = (
        (
            await db.execute(
                select(cycle)
                .where(
                    cycle.enterprise_id == version.enterprise_id,
                    cycle.cost_version_id == version.id,
                    cycle.period_end > cut,
                )
                .order_by(cycle.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )
    if not cycles:
        return
    cycle_ids = [row.id for row in cycles]
    period = SubscriptionCostPeriod
    periods = (
        (
            await db.execute(
                select(period)
                .where(
                    period.subscription_cycle_id.in_(cycle_ids),
                )
                .order_by(period.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )

    def check_unused(projection: SubscriptionBillingCycle | SubscriptionCostPeriod) -> None:
        if (
            projection.period_start < cut
            or projection.status != "open"
            or projection.closed_at is not None
            or projection.total_usage_quota_eq
            or projection.allocated_base_cost
            or projection.close_usage_cutoff_id is not None
            or projection.close_cursor_usage_record_id is not None
            or projection.unresolved_attempt_count_at_close
        ):
            raise CostingError("subscription_cycle_already_used")

    for billing in cycles:
        check_unused(billing)
    for cost_period in periods:
        check_unused(cost_period)
    capacity = (
        await db.execute(
            select(SubscriptionCapacityCycle.id)
            .where(
                SubscriptionCapacityCycle.subscription_cycle_id.in_(cycle_ids),
            )
            .limit(1)
            .with_for_update(read=True)
        )
    ).scalar_one_or_none()
    if capacity is not None:
        raise CostingError("subscription_cycle_already_used")
    await db.execute(delete(period).where(period.subscription_cycle_id.in_(cycle_ids)))
    await db.execute(delete(cycle).where(cycle.id.in_(cycle_ids)))


async def publish_cost_version_draft(
    db: AsyncSession,
    *,
    version: ProviderAccountCostVersion,
    account_id: int,
    approved_by_user_id: int,
    supersede_active: bool = False,
    expected_version: int | None = None,
) -> ProviderAccountCostVersion:
    """Validate and activate a draft cost version without committing."""
    # 根据 version.provider_account_id != account_id 选择对应业务分支。
    if version.provider_account_id != account_id:
        raise CostingError("provider_cost_version_not_found", status_code=404)
    await db.flush()
    # The account serializes even two concurrent first publications (no active row to lock).
    account = (
        await db.execute(
            select(ProviderAccount)
            .where(
                ProviderAccount.id == account_id,
                ProviderAccount.scope == "enterprise",
                ProviderAccount.scope_key == f"enterprise:{version.enterprise_id}",
                ProviderAccount.enterprise_id == version.enterprise_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if account is None:
        raise CostingError("enterprise_provider_account_required", status_code=404)
    locked = (
        await db.execute(
            select(ProviderAccountCostVersion)
            .where(
                ProviderAccountCostVersion.id == version.id,
                ProviderAccountCostVersion.provider_account_id == account_id,
                ProviderAccountCostVersion.enterprise_id == account.enterprise_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if locked is None:
        raise CostingError("provider_cost_version_not_found", status_code=404)
    version = locked
    if expected_version is not None and version.version != expected_version:
        raise CostingError("provider_cost_version_changed")
    if version.status != "draft":
        raise CostingError("provider_cost_version_not_draft")
    if version.effective_to is not None and version.effective_to <= version.effective_from:
        raise CostingError("provider_cost_version_interval_invalid")
    await _validate_cost_terms(db, account, version)
    active_versions = (
        (
            await db.execute(
                select(ProviderAccountCostVersion)
                .where(
                    ProviderAccountCostVersion.enterprise_id == account.enterprise_id,
                    ProviderAccountCostVersion.provider_account_id == account_id,
                    ProviderAccountCostVersion.status == "active",
                )
                .order_by(ProviderAccountCostVersion.effective_from, ProviderAccountCostVersion.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )
    start = version.effective_from
    overlaps = [
        item
        for item in active_versions
        if (item.effective_to is None or start < item.effective_to)
        and (version.effective_to is None or item.effective_from < version.effective_to)
    ]
    previous = overlaps[0] if overlaps else None
    if previous is not None:
        if not supersede_active or len(overlaps) > 1 or previous.effective_from >= start:
            raise CostingError("provider_cost_version_effective_interval_overlap")
        if previous.cost_mode == "subscription":
            _check_billing_boundary(previous, start)
        # Never truncate a price already frozen on a later dispatch.
        used = (
            await db.execute(
                select(ProviderAttempt.id)
                .where(
                    ProviderAttempt.account_id == account_id,
                    ProviderAttempt.cost_version_id_at_dispatch == previous.id,
                    ProviderAttempt.prepared_at >= start,
                )
                .limit(1)
                .with_for_update(read=True)
            )
        ).scalar_one_or_none()
        if used is not None:
            raise CostingError("provider_cost_version_already_used")
    if version.cost_mode == "subscription":
        prior = [row for row in active_versions if row.cost_mode == "subscription" and row.effective_from < start]
        if prior and prior[-1] is not previous and prior[-1].effective_to != start:
            raise CostingError("subscription_cost_change_requires_billing_boundary")
    if previous is not None:
        if previous.cost_mode == "subscription":
            await _clear_unused_projections(db, previous, start)
        previous.effective_to = start
        previous.version = int(previous.version or 1) + 1
    version.status = "active"
    # 准备 version.approved_by_user_id，作为当前流程的中间状态或输出数据。
    version.approved_by_user_id = approved_by_user_id
    # 准备 version.version，作为当前流程的中间状态或输出数据。
    version.version = int(version.version or 1) + 1
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return version


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "create_cost_rate_line",
    "create_cost_version_draft",
    "publish_cost_version_draft",
]
