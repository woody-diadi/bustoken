"""Actual-cost calculations, closing, and reconciliation services.

实际成本计价、订阅关账分摊与对账差异服务。

核心路径：PAYG 即时计提、订阅按 QUOTA-EQ 比例分摊、账单只记净差异。
"""

# 模块说明：实现 application 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 monthrange 依赖，使 application 使用标准接口完成其职责
from calendar import monthrange

# 装配 defaultdict 依赖，使 application 使用标准接口完成其职责
from collections import defaultdict

# 装配 Iterable, Mapping, Sequence 依赖，使 application 使用标准接口完成其职责
from collections.abc import Iterable, Mapping, Sequence

# 装配 UTC, datetime, timedelta 依赖，使 application 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal, localcontext 依赖，使 application 使用标准接口完成其职责
from decimal import Decimal, localcontext

# 相邻边界构成连续账期，不需要额外构造切片副本。
from itertools import pairwise

# 装配 Any, Protocol 依赖，使 application 使用标准接口完成其职责
from typing import Any, Protocol

# 装配 ZoneInfo 依赖，使 application 使用标准接口完成其职责
from zoneinfo import ZoneInfo

# 复用共享边界 app.domains.accounting.rate_resolver，避免在本模块复制其规则
from app.domains.accounting.rate_resolver import normalize_service_tier

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    ZERO,
    BillingCycleBoundary,
    CloseUnitRef,
    CostEntryDraft,
    CostingError,
    CostMode,
    CostVersionSnapshot,
    DimensionRate,
    Direction,
    EntryType,
    FxSnapshot,
    PricingStrategy,
    RecognitionPeriod,
    StatementMatchResult,
    SubscriptionAllocationResult,
    SubscriptionCloseBatchResult,
    SubscriptionCloseUnit,
    SubscriptionUsage,
    UsageCostReasonCode,
    UsageValuedEvent,
    decimal_value,
    payload_digest,
    round_money,
)

# 复用共享边界 app.domains.costing.settlement_calculation，避免在本模块复制其规则
from app.domains.costing.settlement_calculation import settlement_from_base, settlement_progress


# 业务意图：组装 CostEntryDraft，并基于规范 payload 生成 payload_hash。
def _entry(
    *,
    event: UsageValuedEvent | None,
    enterprise_id: int,
    provider_account_id: int,
    entry_type: EntryType,
    direction: Direction,
    settlement_amount: Decimal,
    settlement_currency: str,
    fx: FxSnapshot,
    base_amount: Decimal,
    calculation_snapshot: Mapping[str, Any],
    recognition_basis: str,
    occurred_at: datetime,
    idempotency_key: str,
    usage_record_id: int | None = None,
    cost_version_id: int | None = None,
    subscription_cycle_id: int | None = None,
    subscription_cost_period_id: int | None = None,
    quota_eq_amount: Decimal | None = None,
    source_statement_item_id: int | None = None,
    reversal_of_id: int | None = None,
    reason_code: str | None = None,
    approved_by_user_id: int | None = None,
) -> CostEntryDraft:
    """组装 CostEntryDraft，并基于规范 payload 生成 payload_hash。"""
    # payload_hash 覆盖入账所需的全部事实，幂等冲突时可据此识别同键不同内容。
    payload = {
        "event_id": event.event_id if event else None,
        "enterprise_id": enterprise_id,
        "provider_account_id": provider_account_id,
        "entry_type": entry_type.value,
        "direction": direction.value,
        "settlement_amount": settlement_amount,
        "settlement_currency": settlement_currency,
        "fx_rate_version_id": fx.rate_version_id,
        "fx_rate_to_base": fx.rate,
        "base_amount": base_amount,
        "base_currency": fx.base_currency,
        "usage_record_id": usage_record_id,
        "cost_version_id": cost_version_id,
        "subscription_cycle_id": subscription_cycle_id,
        "subscription_cost_period_id": subscription_cost_period_id,
        "source_statement_item_id": source_statement_item_id,
        "reversal_of_id": reversal_of_id,
        "reason_code": reason_code,
        "calculation_snapshot": dict(calculation_snapshot),
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CostEntryDraft(
        enterprise_id=enterprise_id,
        provider_account_id=provider_account_id,
        entry_type=entry_type,
        direction=direction,
        settlement_amount=settlement_amount,
        settlement_currency=settlement_currency,
        fx=fx,
        base_amount=base_amount,
        base_currency=fx.base_currency,
        calculation_snapshot=calculation_snapshot,
        recognition_basis=recognition_basis,
        occurred_at=occurred_at,
        idempotency_key=idempotency_key,
        payload_hash=payload_digest(payload),
        usage_record_id=usage_record_id,
        cost_version_id=cost_version_id,
        subscription_cycle_id=subscription_cycle_id,
        subscription_cost_period_id=subscription_cost_period_id,
        quota_eq_amount=quota_eq_amount,
        source_statement_item_id=source_statement_item_id,
        reversal_of_id=reversal_of_id,
        reason_code=reason_code,
        approved_by_user_id=approved_by_user_id,
    )


# 业务意图：Calculate immutable PAYG contract accruals from frozen inputs.
class PaygCostCalculator:
    """
    Calculate immutable PAYG contract accruals from frozen inputs.

    基于冻结输入计算不可变 PAYG 合同计提分录。
    """

    # 业务意图：按成本版本策略计算 PAYG 结算额与本位币金额。
    @staticmethod
    def calculate(
        event: UsageValuedEvent,
        *,
        version: CostVersionSnapshot,
        fx: FxSnapshot,
        rounding_scale: int,
        rate_lines: Sequence[DimensionRate] = (),
        provider_model_id: int | None = None,
        service_tier: str = "standard",
        required_dimensions: Iterable[str] | None = None,
    ) -> CostEntryDraft | None:
        """
        按成本版本策略计算 PAYG 结算额与本位币金额。

        路径选择：
        - ZERO_COST / STATEMENT_ONLY → 不写计提（返回 None）
        - DIMENSION_RATES → 各维度 quantity/unit_size×单价 求和
        最后应用 minimum_charge，再 ×FX 并按企业 scale 半入。
        """
        # 先核对企业与账户归属，避免调用方用别的租户快照计算本企业分录。
        if version.enterprise_id != event.enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("cost_version_enterprise_mismatch")
        # 根据 version.provider_account_id != event.provider_account_id 选择对应业务分支。
        if version.provider_account_id != event.provider_account_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("cost_version_account_mismatch")
        # 根据 version.cost_mode is CostMode.ZERO_COST 选择对应业务分支。
        if version.cost_mode is CostMode.ZERO_COST:
            # 零成本模式是明确的“不计提”合同，不产生零金额台账噪声。
            return None
        # 根据 version.cost_mode is CostMode.SUBSCRIPTION 选择对应业务分支。
        if version.cost_mode is CostMode.SUBSCRIPTION:
            # 订阅金额须等周期关账后统一分摊，不能在单条用量路径重复计提。
            raise CostingError("subscription_cost_pending_allocation")
        # 准备 strategy，作为当前流程的中间状态或输出数据。
        strategy = version.pricing_strategy
        # 根据 strategy is PricingStrategy.STATEMENT_ONLY 选择对应业务分支。
        if strategy is PricingStrategy.STATEMENT_ONLY:
            # statement-only 只接受上游账单作为成本来源，PAYG 即时计提在此跳过。
            return None
        # 根据 version.settlement_currency != fx.settlement_currency 选择对应业务分支。
        if version.settlement_currency != fx.settlement_currency:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("cost_fx_currency_mismatch")

        # 将选中的合同、汇率与舍入参数先写入快照，保证分录可独立审计和重放。
        formula: dict[str, Any] = {
            "formula_version": version.formula_version,
            "pricing_strategy": strategy.value if strategy else None,
            "quota_eq_amount": format(event.quota_eq_amount, "f"),
            "normalized_quantities": {key: format(value, "f") for key, value in event.normalized_quantities.items()},
            "fx": {
                "rate_version_id": fx.rate_version_id,
                "rate": format(fx.rate, "f"),
                "selected_at": fx.selected_at.isoformat(),
                "reason_code": fx.reason_code,
            },
            "rounding_scale": rounding_scale,
            "rounding_mode": "ROUND_HALF_UP",
        }
        # 按维度单价；同维度优先匹配带 provider_model_id 的费率行。
        if strategy is PricingStrategy.DIMENSION_RATES:
            # 准备 selected，作为当前流程的中间状态或输出数据。
            selected: dict[str, DimensionRate] = {}
            # 遍历 rate_lines，逐项执行当前集合的处理逻辑。
            for line in rate_lines:
                # 先按服务层级和模型过滤，再让具体模型费率覆盖通用费率。
                if normalize_service_tier(line.service_tier) != normalize_service_tier(service_tier):
                    # 根据当前条件调整循环控制流。
                    continue
                # 根据 line.provider_model_id not in {None, provider_model_id} 选择对应业务分支。
                if line.provider_model_id not in {None, provider_model_id}:
                    # 根据当前条件调整循环控制流。
                    continue
                # 调用 get 获取 current，供后续业务分支继续处理。
                current = selected.get(line.usage_dimension)
                # 根据 current is None or (current.provider_model_id is None and line.provider_model_id… 选择对应业务分支。
                if current is None or (current.provider_model_id is None and line.provider_model_id is not None):
                    # 准备 selected[line.usage_dimension]，作为当前流程的中间状态或输出数据。
                    selected[line.usage_dimension] = line
            # 调用 set 获取 expected，供后续业务分支继续处理。
            expected = set(required_dimensions or ())
            # 根据 not expected 选择对应业务分支。
            if not expected:
                # 未显式声明维度时，只对本次事件中实际产生的非零维度收费。
                # per_request is an activity counter unless the contract explicitly prices it.
                expected = {
                    name
                    for name, quantity in event.normalized_quantities.items()
                    if quantity != ZERO and name != "total_tokens" and (name != "per_request" or name in selected)
                }
            # 调用 sorted 获取 missing，供后续业务分支继续处理。
            missing = sorted(expected - selected.keys())
            # 根据 missing 选择对应业务分支。
            if missing:
                # 费率不完整时宁可失败也不落不完整金额，避免静默低计费。
                raise CostingError("cost_dimension_rates_incomplete", details={"missing_dimensions": missing})
            # 准备 raw，作为当前流程的中间状态或输出数据。
            raw = ZERO
            # 准备 components，作为当前流程的中间状态或输出数据。
            components: list[dict[str, str]] = []
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with localcontext() as context:
                # 准备 context.prec，作为当前流程的中间状态或输出数据。
                context.prec = 64
                # 中间计算提高精度，最终只在企业本位币口径统一舍入一次。
                for name in sorted(expected):
                    # 准备 line，作为当前流程的中间状态或输出数据。
                    line = selected[name]
                    # 调用 get 获取 quantity，供后续业务分支继续处理。
                    quantity = event.normalized_quantities.get(name, ZERO)
                    # 准备 amount，作为当前流程的中间状态或输出数据。
                    amount = quantity / line.unit_size * line.settlement_unit_rate
                    # 准备 raw，作为当前流程的中间状态或输出数据。
                    raw += amount
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    components.append(
                        {
                            "usage_dimension": name,
                            "quantity": format(quantity, "f"),
                            "unit_size": format(line.unit_size, "f"),
                            "settlement_unit_rate": format(line.settlement_unit_rate, "f"),
                            "raw_amount": format(amount, "f"),
                        }
                    )
            # 调用 update 完成当前阶段的外部交互或状态处理。
            formula.update(
                {
                    "components": components,
                    "raw_settlement_amount": format(raw, "f"),
                }
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("unsupported_payg_pricing_strategy")

        # 最低消费在结算币口径应用，再换算本位币
        settlement = max(version.minimum_charge, raw)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with localcontext() as context:
            # 准备 context.prec，作为当前流程的中间状态或输出数据。
            context.prec = 64
            # 准备 unrounded_base，作为当前流程的中间状态或输出数据。
            unrounded_base = settlement * fx.rate
        # 调用 round_money 获取 base，供后续业务分支继续处理。
        base = round_money(unrounded_base, rounding_scale)
        # 调用 update 完成当前阶段的外部交互或状态处理。
        formula.update(
            {
                "minimum_charge": format(version.minimum_charge, "f"),
                "settlement_amount": format(settlement, "f"),
                "unrounded_base_amount": format(unrounded_base, "f"),
                "base_amount": format(base, "f"),
                "rounding_difference": format(base - unrounded_base, "f"),
            }
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _entry(
            event=event,
            enterprise_id=event.enterprise_id,
            provider_account_id=event.provider_account_id,
            entry_type=EntryType.PAYG_USAGE,
            direction=event.direction,
            settlement_amount=settlement,
            settlement_currency=version.settlement_currency or fx.settlement_currency,
            fx=fx,
            base_amount=base,
            calculation_snapshot=formula,
            recognition_basis="contract_accrual",
            occurred_at=event.accounted_at,
            idempotency_key=f"usage-valued:{event.event_id}:payg-v1",
            usage_record_id=event.usage_record_id,
            cost_version_id=version.id,
            quota_eq_amount=event.quota_eq_amount,
        )

    # 业务意图：对原分录做精确金额/方向翻转的冲正分录。
    @staticmethod
    def reverse(
        event: UsageValuedEvent,
        *,
        original_entry_id: int,
        original: CostEntryDraft,
    ) -> CostEntryDraft:
        """对原分录做精确金额/方向翻转的冲正分录。"""
        # 冲正沿用原汇率、金额和版本，只翻转方向，并保留原分录引用以便审计。
        snapshot = {
            "formula_version": "exact-cost-reversal-v1",
            "reversal_of_id": original_entry_id,
            "original_payload_hash": original.payload_hash,
            "correction_group_key": event.correction_group_key,
        }
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _entry(
            event=event,
            enterprise_id=event.enterprise_id,
            provider_account_id=original.provider_account_id,
            entry_type=EntryType.REVERSAL,
            direction=(Direction.CREDIT if original.direction is Direction.DEBIT else Direction.DEBIT),
            settlement_amount=original.settlement_amount,
            settlement_currency=original.settlement_currency,
            fx=original.fx,
            base_amount=original.base_amount,
            calculation_snapshot=snapshot,
            recognition_basis=original.recognition_basis,
            occurred_at=event.accounted_at,
            idempotency_key=f"usage-valued:{event.event_id}:cost-reversal-v1",
            usage_record_id=event.usage_record_id,
            cost_version_id=original.cost_version_id,
            subscription_cycle_id=original.subscription_cycle_id,
            subscription_cost_period_id=original.subscription_cost_period_id,
            quota_eq_amount=event.quota_eq_amount,
            reversal_of_id=original_entry_id,
            reason_code=UsageCostReasonCode.USAGE_FACT_REVERSAL.value,
        )


# 业务意图：Deterministic, bounded-memory subscription recognition allocator.
class SubscriptionAllocator:
    """
    Deterministic, bounded-memory subscription recognition allocator.

    确定性、有界内存的订阅确认额分摊器。
    """

    # 业务意图：将确认额按正 QUOTA-EQ 比例分摊到用量；无用量记 idle，净 0 记 unallocated。
    @staticmethod
    def close(
        *,
        enterprise_id: int,
        provider_account_id: int,
        cost_version_id: int,
        recognition_base_amount: Decimal,
        settlement_currency: str,
        fx: FxSnapshot,
        usages: Sequence[SubscriptionUsage],
        rounding_scale: int,
        occurred_at: datetime,
        subscription_cycle_id: int,
        subscription_cost_period_id: int | None = None,
        idempotency_prefix: str,
        recognition_settlement_amount: Decimal | None = None,
    ) -> SubscriptionAllocationResult:
        """
        将确认额按正 QUOTA-EQ 比例分摊到用量；无用量记 idle，净 0 记 unallocated。

        最后一条用量吸收舍入差，保证 allocated == recognition。
        """
        # 调用 decimal_value 获取 recognition，供后续业务分支继续处理。
        recognition = decimal_value(recognition_base_amount, "recognition_base_amount")
        # 准备 native_recognition，作为当前流程的中间状态或输出数据。
        native_recognition = (
            decimal_value(recognition_settlement_amount, "recognition_settlement_amount")
            if recognition_settlement_amount is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else settlement_from_base(recognition, fx.rate)
        )
        # 先按 usage id 排序，保证重试、分块和不同数据库返回顺序都得到同一结果。
        ordered = sorted(usages, key=lambda item: item.usage_record_id)
        # 调用 sum 获取 net_total，供后续业务分支继续处理。
        net_total = sum((item.quota_eq_amount for item in ordered), ZERO)
        # 准备 positive，作为当前流程的中间状态或输出数据。
        positive = [item for item in ordered if item.quota_eq_amount > ZERO]
        # 根据 net_total < ZERO 选择对应业务分支。
        if net_total < ZERO:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_net_usage_negative")
        # 准备 entries，作为当前流程的中间状态或输出数据。
        entries: list[CostEntryDraft] = []

        # 准备 common，作为当前流程的中间状态或输出数据。
        common = {
            "recognition_base_amount": format(recognition, "f"),
            "rounding_scale": rounding_scale,
            "rounding_mode": "ROUND_HALF_UP",
            "formula_version": "subscription-quota-eq-allocation-v1",
        }
        # 无合格用量：整笔确认额记为订阅闲置成本
        if not ordered:
            # 准备 snapshot，作为当前流程的中间状态或输出数据。
            snapshot = {**common, "allocation_case": "no_usage"}
            # 调用 append 完成当前阶段的外部交互或状态处理。
            entries.append(
                _entry(
                    event=None,
                    enterprise_id=enterprise_id,
                    provider_account_id=provider_account_id,
                    entry_type=EntryType.SUBSCRIPTION_IDLE,
                    direction=Direction.DEBIT,
                    settlement_amount=native_recognition,
                    settlement_currency=settlement_currency,
                    fx=fx,
                    base_amount=recognition,
                    calculation_snapshot=snapshot,
                    recognition_basis="subscription_allocation",
                    occurred_at=occurred_at,
                    idempotency_key=f"{idempotency_prefix}:idle",
                    cost_version_id=cost_version_id,
                    subscription_cycle_id=subscription_cycle_id,
                    subscription_cost_period_id=subscription_cost_period_id,
                )
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SubscriptionAllocationResult(tuple(entries), ZERO, ZERO, recognition, recognition)
        # 有用量但净 QUOTA-EQ 为 0：无法按比例分摊，整笔记 unallocated
        if net_total == ZERO:
            # 准备 snapshot，作为当前流程的中间状态或输出数据。
            snapshot = {
                **common,
                "allocation_case": "usage_with_zero_quota_eq",
                "usage_record_ids": [item.usage_record_id for item in ordered],
            }
            # 调用 append 完成当前阶段的外部交互或状态处理。
            entries.append(
                _entry(
                    event=None,
                    enterprise_id=enterprise_id,
                    provider_account_id=provider_account_id,
                    entry_type=EntryType.ZERO_QUOTA_EQ_UNALLOCATED,
                    direction=Direction.DEBIT,
                    settlement_amount=native_recognition,
                    settlement_currency=settlement_currency,
                    fx=fx,
                    base_amount=recognition,
                    calculation_snapshot=snapshot,
                    recognition_basis="subscription_allocation",
                    occurred_at=occurred_at,
                    idempotency_key=f"{idempotency_prefix}:zero-quota-eq",
                    cost_version_id=cost_version_id,
                    subscription_cycle_id=subscription_cycle_id,
                    subscription_cost_period_id=subscription_cost_period_id,
                )
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SubscriptionAllocationResult(tuple(entries), ZERO, recognition, ZERO, recognition)
        # 根据 not positive 选择对应业务分支。
        if not positive:
            # 净值为正却没有正用量意味着输入互相矛盾，不能伪造分摊对象。
            raise CostingError("subscription_positive_usage_missing")

        # 准备 allocated，作为当前流程的中间状态或输出数据。
        allocated = ZERO
        # 准备 native_allocated，作为当前流程的中间状态或输出数据。
        native_allocated = ZERO
        # 准备 native_base_cursor，作为当前流程的中间状态或输出数据。
        native_base_cursor = ZERO
        # 遍历 enumerate(positive)，逐项执行当前集合的处理逻辑。
        for index, usage in enumerate(positive):
            # 最后一条吸收舍入差，保证控制合计严格闭合
            if index == len(positive) - 1:
                # 准备 amount，作为当前流程的中间状态或输出数据。
                amount = recognition - allocated
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                with localcontext() as context:
                    # 准备 context.prec，作为当前流程的中间状态或输出数据。
                    context.prec = 64
                    # 准备 raw，作为当前流程的中间状态或输出数据。
                    raw = recognition * usage.quota_eq_amount / net_total
                # 调用 min 获取 amount，供后续业务分支继续处理。
                amount = min(round_money(raw, rounding_scale), recognition - allocated)
                # 准备 allocated，作为当前流程的中间状态或输出数据。
                allocated += amount
            # 准备 native_base_cursor，作为当前流程的中间状态或输出数据。
            native_base_cursor += amount
            # 准备 native_total，作为当前流程的中间状态或输出数据。
            native_total = (
                native_recognition
                if index == len(positive) - 1
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else settlement_progress(native_base_cursor, recognition, native_recognition)
            )
            # 准备 native_amount，作为当前流程的中间状态或输出数据。
            native_amount = native_total - native_allocated
            # 准备 native_allocated，作为当前流程的中间状态或输出数据。
            native_allocated = native_total
            # 准备 snapshot，作为当前流程的中间状态或输出数据。
            snapshot = {
                **common,
                "allocation_case": "positive_quota_eq",
                "total_usage_quota_eq": format(net_total, "f"),
                "usage_quota_eq": format(usage.quota_eq_amount, "f"),
                "allocation_order": index + 1,
                "absorbs_rounding_difference": index == len(positive) - 1,
            }
            # 调用 append 完成当前阶段的外部交互或状态处理。
            entries.append(
                _entry(
                    event=None,
                    enterprise_id=enterprise_id,
                    provider_account_id=provider_account_id,
                    entry_type=EntryType.SUBSCRIPTION_ALLOCATION,
                    direction=Direction.DEBIT,
                    settlement_amount=native_amount,
                    settlement_currency=settlement_currency,
                    fx=fx,
                    base_amount=amount,
                    calculation_snapshot=snapshot,
                    recognition_basis="subscription_allocation",
                    occurred_at=occurred_at,
                    idempotency_key=f"{idempotency_prefix}:usage:{usage.usage_record_id}",
                    usage_record_id=usage.usage_record_id,
                    cost_version_id=cost_version_id,
                    subscription_cycle_id=subscription_cycle_id,
                    subscription_cost_period_id=subscription_cost_period_id,
                    quota_eq_amount=abs(usage.quota_eq_amount),
                )
            )
        # 调用 sum 获取 allocated，供后续业务分支继续处理。
        allocated = sum((entry.base_amount for entry in entries), ZERO)
        # 根据 allocated != recognition 选择对应业务分支。
        if allocated != recognition:
            # 控制合计必须闭合，否则下游关账状态不能安全推进。
            raise CostingError("subscription_allocation_not_closed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SubscriptionAllocationResult(tuple(entries), net_total, allocated, ZERO, recognition)

    # 业务意图：Apply D-06=B without rewriting closed allocations.
    @staticmethod
    def late_change(
        *,
        enterprise_id: int,
        provider_account_id: int,
        cost_version_id: int,
        settlement_currency: str,
        fx: FxSnapshot,
        occurred_at: datetime,
        subscription_cycle_id: int,
        subscription_cost_period_id: int | None,
        original_entry_id: int | None,
        original_base_amount: Decimal,
        new_usage_record_id: int | None,
        new_allocated_base_amount: Decimal,
        idempotency_prefix: str,
    ) -> tuple[CostEntryDraft, ...]:
        """
        Apply D-06=B without rewriting closed allocations.

        关账后晚到纠正：精确冲原分摊 + 新分摊 + 控制合计差异（不改写历史）。

        The original request allocation is reversed exactly. Any replacement request gets
        its explicit amount; the remaining control-total difference is a unit-level variance.
        """

        # 调用 decimal_value 获取 original，供后续业务分支继续处理。
        original = decimal_value(original_base_amount, "original_base_amount")
        # 调用 decimal_value 获取 replacement，供后续业务分支继续处理。
        replacement = decimal_value(new_allocated_base_amount, "new_allocated_base_amount")
        # 晚到变更只追加新事实；原分摊通过冲正保留，历史分录本身不被改写。
        entries: list[CostEntryDraft] = []
        # 根据 original_entry_id is not None and original > ZERO 选择对应业务分支。
        if original_entry_id is not None and original > ZERO:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            entries.append(
                _entry(
                    event=None,
                    enterprise_id=enterprise_id,
                    provider_account_id=provider_account_id,
                    entry_type=EntryType.REVERSAL,
                    direction=Direction.CREDIT,
                    settlement_amount=settlement_from_base(original, fx.rate),
                    settlement_currency=settlement_currency,
                    fx=fx,
                    base_amount=original,
                    calculation_snapshot={
                        "formula_version": "subscription-late-change-v1",
                        "operation": "exact_original_allocation_reversal",
                    },
                    recognition_basis="subscription_allocation",
                    occurred_at=occurred_at,
                    idempotency_key=f"{idempotency_prefix}:reverse:{original_entry_id}",
                    cost_version_id=cost_version_id,
                    subscription_cycle_id=subscription_cycle_id,
                    subscription_cost_period_id=subscription_cost_period_id,
                    reversal_of_id=original_entry_id,
                    reason_code=UsageCostReasonCode.LATE_USAGE_CORRECTION.value,
                )
            )
        # 根据 new_usage_record_id is not None and replacement > ZERO 选择对应业务分支。
        if new_usage_record_id is not None and replacement > ZERO:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            entries.append(
                _entry(
                    event=None,
                    enterprise_id=enterprise_id,
                    provider_account_id=provider_account_id,
                    entry_type=EntryType.SUBSCRIPTION_ALLOCATION,
                    direction=Direction.DEBIT,
                    settlement_amount=settlement_from_base(replacement, fx.rate),
                    settlement_currency=settlement_currency,
                    fx=fx,
                    base_amount=replacement,
                    calculation_snapshot={
                        "formula_version": "subscription-late-change-v1",
                        "operation": "late_replacement_allocation",
                    },
                    recognition_basis="subscription_allocation",
                    occurred_at=occurred_at,
                    idempotency_key=f"{idempotency_prefix}:replacement:{new_usage_record_id}",
                    usage_record_id=new_usage_record_id,
                    cost_version_id=cost_version_id,
                    subscription_cycle_id=subscription_cycle_id,
                    subscription_cost_period_id=subscription_cost_period_id,
                )
            )
        # 准备 variance，作为当前流程的中间状态或输出数据。
        variance = original - replacement
        # 根据 variance != ZERO 选择对应业务分支。
        if variance != ZERO:
            # 原额与替代额的差异单列控制分录，保持这一关账单元的净额可追踪。
            entries.append(
                _entry(
                    event=None,
                    enterprise_id=enterprise_id,
                    provider_account_id=provider_account_id,
                    entry_type=EntryType.LATE_ALLOCATION_VARIANCE,
                    direction=Direction.DEBIT if variance > ZERO else Direction.CREDIT,
                    settlement_amount=abs(
                        settlement_from_base(original, fx.rate) - settlement_from_base(replacement, fx.rate)
                    ),
                    settlement_currency=settlement_currency,
                    fx=fx,
                    base_amount=abs(variance),
                    calculation_snapshot={
                        "formula_version": "subscription-late-change-v1",
                        "operation": "control_total_variance",
                        "original_base_amount": format(original, "f"),
                        "replacement_base_amount": format(replacement, "f"),
                    },
                    recognition_basis="subscription_allocation",
                    occurred_at=occurred_at,
                    idempotency_key=f"{idempotency_prefix}:variance",
                    cost_version_id=cost_version_id,
                    subscription_cycle_id=subscription_cycle_id,
                    subscription_cost_period_id=subscription_cost_period_id,
                    reason_code=UsageCostReasonCode.LATE_ALLOCATION_CONTROL_TOTAL.value,
                )
            )
        # 根据 sum((entry.signed_base_amount for entry in entries), ZERO) != ZERO 选择对应业务分支。
        if sum((entry.signed_base_amount for entry in entries), ZERO) != ZERO:
            # 冲正、替代与差异三者必须互相抵销，防止晚到修正制造额外成本。
            raise CostingError("late_allocation_variance_not_closed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(entries)


# 业务意图：订阅关账仓储端口（准备/批取/写分录/推进游标）。
class SubscriptionCloseRepositoryPort(Protocol):
    """订阅关账仓储端口（准备/批取/写分录/推进游标）。"""

    # 业务意图：锁定并准备关账单元状态。
    async def prepare_close(self, unit_ref: CloseUnitRef, *, at: datetime) -> SubscriptionCloseUnit:
        """锁定并准备关账单元状态。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按游标加载下一批合格用量。
    async def load_close_batch(
        self,
        unit: SubscriptionCloseUnit,
        *,
        after_usage_record_id: int | None,
        limit: int,
    ) -> tuple[SubscriptionUsage, ...]:
        """按游标加载下一批合格用量。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：追加关账分录。
    async def append_close_entry(self, entry: CostEntryDraft) -> None:
        """追加关账分录。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：更新游标、已分摊额与状态。
    async def advance_close(
        self,
        unit_ref: CloseUnitRef,
        *,
        cursor: int | None,
        allocated_base_cost: Decimal,
        status: str,
        at: datetime,
    ) -> None:
        """更新游标、已分摊额与状态。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：Re-entrant, deterministic chunk closer using a frozen usage high-water mark.
class SubscriptionClosingService:
    """
    Re-entrant, deterministic chunk closer using a frozen usage high-water mark.

    可重入分块关账服务：用量高水位冻结后按批分摊。
    """

    # 业务意图：注入关账仓储端口。
    def __init__(self, repository: SubscriptionCloseRepositoryPort) -> None:
        """注入关账仓储端口。"""
        # 准备 self._repository，作为当前流程的中间状态或输出数据。
        self._repository = repository

    # 业务意图：执行一批关账：处理 idle/零 QUOTA-EQ 或正用量分摊并推进游标。
    async def run_batch(
        self,
        unit_ref: CloseUnitRef,
        *,
        at: datetime,
        batch_size: int = 500,
    ) -> SubscriptionCloseBatchResult:
        """执行一批关账：处理 idle/零 QUOTA-EQ 或正用量分摊并推进游标。"""
        unit = await self._repository.prepare_close(unit_ref, at=at)
        # 根据 unit.status == 'closed' 选择对应业务分支。
        if unit.status == "closed":
            # 关账是可重入的：已完成单元返回 replay 结果，不重复追加事实分录。
            return SubscriptionCloseBatchResult(
                unit.unit_id, "closed", 0, unit.close_cursor_usage_record_id, (), replayed=True
            )
        # 根据 unit.unresolved_attempt_count 选择对应业务分支。
        if unit.unresolved_attempt_count:
            # 存在未决请求计提时先暂停关账，避免订阅确认额遗漏仍在途的用量。
            raise CostingError("subscription_close_unresolved_attempts", retryable=True)
        # 根据 unit.close_usage_cutoff_id is None 选择对应业务分支。
        if unit.close_usage_cutoff_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_close_cutoff_missing")
        # 准备 prefix，作为当前流程的中间状态或输出数据。
        prefix = (
            f"cost-period:{unit.subscription_cost_period_id}"
            if unit.subscription_cost_period_id is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else f"subscription-cycle:{unit.subscription_cycle_id}"
        )
        # 根据 unit.eligible_usage_count == 0 or unit.total_usage_quota_eq == ZERO 选择对应业务分支。
        if unit.eligible_usage_count == 0 or unit.total_usage_quota_eq == ZERO:
            # 无用量或 QUOTA-EQ 为零由统一分摊器落 idle/unallocated，并一次性闭合单元。
            result = SubscriptionAllocator.close(
                enterprise_id=unit.enterprise_id,
                provider_account_id=unit.provider_account_id,
                cost_version_id=unit.cost_version_id,
                recognition_base_amount=unit.recognition_base_amount,
                recognition_settlement_amount=unit.recognition_settlement_amount,
                settlement_currency=unit.settlement_currency,
                fx=unit.fx,
                usages=(
                    ()
                    if unit.eligible_usage_count == 0
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else (
                        SubscriptionUsage(
                            unit.last_usage_record_id or unit.close_usage_cutoff_id,
                            ZERO,
                            at,
                        ),
                    )
                ),
                rounding_scale=unit.rounding_scale,
                occurred_at=at,
                subscription_cycle_id=unit.subscription_cycle_id,
                subscription_cost_period_id=unit.subscription_cost_period_id,
                idempotency_prefix=prefix,
            )
            # 遍历 result.entries，逐项执行当前集合的处理逻辑。
            for entry in result.entries:
                # 调用 append_close_entry 完成当前阶段的外部交互或状态处理。
                await self._repository.append_close_entry(entry)
            # 调用 advance_close 完成当前阶段的外部交互或状态处理。
            await self._repository.advance_close(
                unit.unit_ref,
                cursor=unit.last_usage_record_id or unit.close_usage_cutoff_id,
                allocated_base_cost=unit.recognition_base_amount,
                status="closed",
                at=at,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SubscriptionCloseBatchResult(
                unit.unit_id,
                "closed",
                unit.eligible_usage_count,
                unit.last_usage_record_id or unit.close_usage_cutoff_id,
                result.entries,
            )

        # 调用 load_close_batch 获取 usages，供后续业务分支继续处理。
        usages = await self._repository.load_close_batch(
            unit,
            after_usage_record_id=unit.close_cursor_usage_record_id,
            # 限制单批大小，保证 worker 重试时事务内存和锁持有时间有上界。
            limit=max(1, min(batch_size, 5000)),
        )
        # 根据 not usages 选择对应业务分支。
        if not usages:
            # 根据 unit.close_cursor_usage_record_id == unit.last_usage_record_id 选择对应业务分支。
            if unit.close_cursor_usage_record_id == unit.last_usage_record_id:
                # 游标已到冻结高水位但本批为空，说明所有合格用量都已处理，可以安全收尾。
                await self._repository.advance_close(
                    unit.unit_ref,
                    cursor=unit.close_cursor_usage_record_id,
                    allocated_base_cost=unit.allocated_base_cost,
                    status="closed",
                    at=at,
                )
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return SubscriptionCloseBatchResult(unit.unit_id, "closed", 0, unit.close_cursor_usage_record_id, ())
            # 游标未到高水位却取不到数据，视为并发/数据异常，交给重试而不是假关账。
            raise CostingError("subscription_close_cursor_stalled", retryable=True)

        # 准备 entries，作为当前流程的中间状态或输出数据。
        entries: list[CostEntryDraft] = []
        # 准备 allocated，作为当前流程的中间状态或输出数据。
        allocated = unit.allocated_base_cost
        # 准备 native_control，作为当前流程的中间状态或输出数据。
        native_control = (
            unit.recognition_settlement_amount
            if unit.recognition_settlement_amount is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else settlement_from_base(unit.recognition_base_amount, unit.fx.rate)
        )
        # 遍历 usages，逐项执行当前集合的处理逻辑。
        for usage in usages:
            # 根据 usage.quota_eq_amount <= ZERO 选择对应业务分支。
            if usage.quota_eq_amount <= ZERO:
                # 负值/零值用量参与高水位推进，但不作为正 QUOTA-EQ 分摊对象。
                continue
            # 准备 is_last，作为当前流程的中间状态或输出数据。
            is_last = usage.usage_record_id == unit.last_usage_record_id
            # 根据 is_last 选择对应业务分支。
            if is_last:
                # 冻结高水位的最后一条正用量吸收全部舍入差，确保总额精确闭合。
                amount = unit.recognition_base_amount - allocated
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                with localcontext() as context:
                    # 准备 context.prec，作为当前流程的中间状态或输出数据。
                    context.prec = 64
                    # 准备 raw，作为当前流程的中间状态或输出数据。
                    raw = unit.recognition_base_amount * usage.quota_eq_amount / unit.total_usage_quota_eq
                # 调用 min 获取 amount，供后续业务分支继续处理。
                amount = min(round_money(raw, unit.rounding_scale), unit.recognition_base_amount - allocated)
            # 调用 _entry 获取 draft，供后续业务分支继续处理。
            draft = _entry(
                event=None,
                enterprise_id=unit.enterprise_id,
                provider_account_id=unit.provider_account_id,
                entry_type=EntryType.SUBSCRIPTION_ALLOCATION,
                direction=Direction.DEBIT,
                settlement_amount=(
                    (
                        native_control
                        if is_last
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else settlement_progress(
                            allocated + amount,
                            unit.recognition_base_amount,
                            native_control,
                        )
                    )
                    - settlement_progress(allocated, unit.recognition_base_amount, native_control)
                ),
                settlement_currency=unit.settlement_currency,
                fx=unit.fx,
                base_amount=amount,
                calculation_snapshot={
                    "formula_version": "subscription-quota-eq-allocation-v1",
                    "close_usage_cutoff_id": unit.close_usage_cutoff_id,
                    "total_usage_quota_eq": format(unit.total_usage_quota_eq, "f"),
                    "usage_quota_eq": format(usage.quota_eq_amount, "f"),
                    "absorbs_rounding_difference": is_last,
                },
                recognition_basis="subscription_allocation",
                occurred_at=at,
                idempotency_key=f"{prefix}:usage:{usage.usage_record_id}",
                usage_record_id=usage.usage_record_id,
                cost_version_id=unit.cost_version_id,
                subscription_cycle_id=unit.subscription_cycle_id,
                subscription_cost_period_id=unit.subscription_cost_period_id,
                quota_eq_amount=usage.quota_eq_amount,
            )
            # 调用 append_close_entry 完成当前阶段的外部交互或状态处理。
            await self._repository.append_close_entry(draft)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            entries.append(draft)
            # 准备 allocated，作为当前流程的中间状态或输出数据。
            allocated += amount

        # 准备 cursor，作为当前流程的中间状态或输出数据。
        cursor = usages[-1].usage_record_id
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = "closed" if cursor == unit.last_usage_record_id else "closing"
        # 根据 status == 'closed' and allocated != unit.recognition_base_amount 选择对应业务分支。
        if status == "closed" and allocated != unit.recognition_base_amount:
            # 只有金额与控制总额同时闭合，游标到顶才允许转为 closed。
            raise CostingError("subscription_allocation_not_closed")
        # 调用 advance_close 完成当前阶段的外部交互或状态处理。
        await self._repository.advance_close(
            unit.unit_ref,
            cursor=cursor,
            allocated_base_cost=allocated,
            status=status,
            at=at,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SubscriptionCloseBatchResult(unit.unit_id, status, len(usages), cursor, tuple(entries))


# 业务意图：返回下月 1 日（同 wall-time 字段）。
def _month_after(value: datetime) -> datetime:
    """返回下月 1 日（同 wall-time 字段）。"""
    # 准备 year，作为当前流程的中间状态或输出数据。
    year = value.year + (1 if value.month == 12 else 0)
    # 准备 month，作为当前流程的中间状态或输出数据。
    month = 1 if value.month == 12 else value.month + 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(year=year, month=month, day=1)


# 业务意图：按锚点日做整月偏移；月末锚点保持月末语义。
def _add_anchor_months(anchor: datetime, month_offset: int) -> datetime:
    """按锚点日做整月偏移；月末锚点保持月末语义。"""
    # 准备 absolute，作为当前流程的中间状态或输出数据。
    absolute = anchor.year * 12 + anchor.month - 1 + month_offset
    # 调用 divmod 获取 (year, month_index)，供后续业务分支继续处理。
    year, month_index = divmod(absolute, 12)
    # 准备 month，作为当前流程的中间状态或输出数据。
    month = month_index + 1
    # 准备 last_day，作为当前流程的中间状态或输出数据。
    last_day = monthrange(year, month)[1]
    # 月末锚点在二月等短月仍保持月末，否则按原日号裁剪到目标月最后一天。
    anchor_is_month_end = anchor.day == monthrange(anchor.year, anchor.month)[1]
    # 准备 day，作为当前流程的中间状态或输出数据。
    day = last_day if anchor_is_month_end else min(anchor.day, last_day)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return anchor.replace(year=year, month=month, day=day)


# 业务意图：Generate true local-calendar billing cycles without fixed-month approximations.
class SubscriptionBillingSchedule:
    """
    Generate true local-calendar billing cycles without fixed-month approximations.

    按本地真实日历生成计费周期边界，避免固定 30 天近似。
    """

    # 业务意图：从 anchor 生成 [start,end) 周期直至 through；支持 custom rrule 子集。
    @staticmethod
    def generate(
        *,
        anchor_at: datetime,
        through: datetime,
        timezone_name: str,
        billing_interval: str,
        interval_count: int = 1,
        custom_billing_rrule: str | None = None,
        first_cycle_no: int = 1,
    ) -> tuple[BillingCycleBoundary, ...]:
        """从 anchor 生成 [start,end) 周期直至 through；支持 custom rrule 子集。"""
        # 根据 isinstance(interval_count, bool) or interval_count <= 0 选择对应业务分支。
        if isinstance(interval_count, bool) or interval_count <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("billing interval count must be positive")
        # 根据 anchor_at.tzinfo is None or through.tzinfo is None 选择对应业务分支。
        if anchor_at.tzinfo is None or through.tzinfo is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("billing schedule timestamps must be timezone-aware")
        # 周期先转到订阅时区计算，再以 UTC 边界输出，跨 DST 时仍遵循当地日历。
        zone = ZoneInfo(timezone_name)
        # 调用 astimezone 获取 anchor，供后续业务分支继续处理。
        anchor = anchor_at.astimezone(zone)
        # 调用 astimezone 获取 limit，供后续业务分支继续处理。
        limit = through.astimezone(zone)
        # 准备 interval，作为当前流程的中间状态或输出数据。
        interval = billing_interval
        # 准备 count，作为当前流程的中间状态或输出数据。
        count = interval_count
        # 根据 interval == 'custom' 选择对应业务分支。
        if interval == "custom":
            # custom 只接受受控的 FREQ/INTERVAL 子集，避免任意 RRULE 改变计费边界。
            values = {}
            # 遍历 (custom_billing_rrule or '').split(';')，逐项执行当前集合的处理逻辑。
            for part in (custom_billing_rrule or "").split(";"):
                # 根据 '=' not in part 选择对应业务分支。
                if "=" not in part:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise CostingError("custom_billing_rrule_invalid")
                # 调用 split 获取 (key, value)，供后续业务分支继续处理。
                key, value = part.split("=", 1)
                # 调用 upper 获取 values[key.upper()]，供后续业务分支继续处理。
                values[key.upper()] = value.upper()
            # 根据 set(values) - {'FREQ', 'INTERVAL'} 选择对应业务分支。
            if set(values) - {"FREQ", "INTERVAL"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("custom_billing_rrule_unsupported")
            # 调用 lower 获取 frequency，供后续业务分支继续处理。
            frequency = values.get("FREQ", "").lower()
            # 根据 frequency not in {'daily', 'weekly', 'monthly', 'yearly'} 选择对应业务分支。
            if frequency not in {"daily", "weekly", "monthly", "yearly"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("custom_billing_rrule_invalid")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 int 获取 count，供后续业务分支继续处理。
                count = int(values.get("INTERVAL", "1"))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("custom_billing_rrule_invalid") from exc
            # 根据 count <= 0 选择对应业务分支。
            if count <= 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("custom_billing_rrule_invalid")
            # 准备 interval，作为当前流程的中间状态或输出数据。
            interval = frequency
        # 根据 interval not in {'daily', 'weekly', 'monthly', 'quarterly', 'yearly'} 选择对应业务分支。
        if interval not in {"daily", "weekly", "monthly", "quarterly", "yearly"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("billing_interval_invalid")

        # 业务意图：按计费间隔计算第 index 个周期起点。
        def boundary(index: int) -> datetime:
            """按计费间隔计算第 index 个周期起点。"""
            # 根据 interval == 'daily' 选择对应业务分支。
            if interval == "daily":
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return anchor + timedelta(days=index * count)
            # 根据 interval == 'weekly' 选择对应业务分支。
            if interval == "weekly":
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return anchor + timedelta(weeks=index * count)
            # 准备 months，作为当前流程的中间状态或输出数据。
            months = count * {"monthly": 1, "quarterly": 3, "yearly": 12}[interval]
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _add_anchor_months(anchor, index * months)

        # 准备 cycles，作为当前流程的中间状态或输出数据。
        cycles: list[BillingCycleBoundary] = []
        # 准备 index，作为当前流程的中间状态或输出数据。
        index = 0
        # 采用半开区间 [start, end)，只生成起点早于 through 的周期边界。
        while boundary(index) < limit:
            # 调用 boundary 获取 start，供后续业务分支继续处理。
            start = boundary(index)
            # 调用 boundary 获取 end，供后续业务分支继续处理。
            end = boundary(index + 1)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            cycles.append(
                BillingCycleBoundary(
                    first_cycle_no + index,
                    start.astimezone(UTC),
                    end.astimezone(UTC),
                )
            )
            # 准备 index，作为当前流程的中间状态或输出数据。
            index += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(cycles)


# 业务意图：Generate continuous calendar-month recognition periods for D-09.
class SubscriptionRecognitionSchedule:
    """
    Generate continuous calendar-month recognition periods for D-09.

    按自然月连续切分确认期间并按服务秒数权重分摊费用。
    """

    # 业务意图：生成 calendar-month 确认期间；最后一期吸收舍入差。
    @staticmethod
    def calendar_months(
        *,
        period_start: datetime,
        period_end: datetime,
        timezone_name: str,
        base_fee_amount: Decimal,
        rounding_scale: int,
    ) -> tuple[RecognitionPeriod, ...]:
        """生成 calendar-month 确认期间；最后一期吸收舍入差。"""
        # 根据 period_start.tzinfo is None or period_end.tzinfo is None 选择对应业务分支。
        if period_start.tzinfo is None or period_end.tzinfo is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("recognition period timestamps must be timezone-aware")
        # 调用 astimezone 获取 start，供后续业务分支继续处理。
        start = period_start.astimezone(ZoneInfo(timezone_name))
        # 调用 astimezone 获取 end，供后续业务分支继续处理。
        end = period_end.astimezone(ZoneInfo(timezone_name))
        # 根据 end <= start 选择对应业务分支。
        if end <= start:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("subscription period is invalid")
        # 准备 boundaries，作为当前流程的中间状态或输出数据。
        boundaries = [start]
        # 调用 _month_after 获取 cursor，供后续业务分支继续处理。
        cursor = _month_after(start.replace(day=1, hour=0, minute=0, second=0, microsecond=0))
        # 以本地自然月切段，再用实际服务秒数计算月内比例。
        while cursor < end:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            boundaries.append(cursor)
            # 调用 _month_after 获取 cursor，供后续业务分支继续处理。
            cursor = _month_after(cursor)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        boundaries.append(end)
        # 准备 weights，作为当前流程的中间状态或输出数据。
        weights: list[Decimal] = []
        # 遍历 pairwise(boundaries)，逐项执行当前集合的处理逻辑。
        for left, right in pairwise(boundaries):
            # 调用 replace 获取 month_start，供后续业务分支继续处理。
            month_start = left.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            # 调用 Decimal 获取 month_seconds，供后续业务分支继续处理。
            month_seconds = Decimal(str((_month_after(month_start) - month_start).total_seconds()))
            # 调用 Decimal 获取 service_seconds，供后续业务分支继续处理。
            service_seconds = Decimal(str((right - left).total_seconds()))
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with localcontext() as context:
                # 准备 context.prec，作为当前流程的中间状态或输出数据。
                context.prec = 64
                # 调用 append 完成当前阶段的外部交互或状态处理。
                weights.append(service_seconds / month_seconds)
        # 调用 sum 获取 total_weight，供后续业务分支继续处理。
        total_weight = sum(weights, ZERO)
        # 调用 decimal_value 获取 fee，供后续业务分支继续处理。
        fee = decimal_value(base_fee_amount, "base_fee_amount")
        # 准备 allocated，作为当前流程的中间状态或输出数据。
        allocated = ZERO
        # 准备 periods，作为当前流程的中间状态或输出数据。
        periods: list[RecognitionPeriod] = []
        # 遍历 enumerate(zip(pairwise(boundaries), weights, strict=True), start=1)，逐项执行当前集合的处理逻辑。
        for index, ((left, right), weight) in enumerate(zip(pairwise(boundaries), weights, strict=True), start=1):
            # 根据 index == len(weights) 选择对应业务分支。
            if index == len(weights):
                # 最后一期直接取余额，消除 Decimal 舍入累积造成的金额缺口。
                amount = fee - allocated
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 在受控上下文中执行操作，退出时自动释放或提交资源。
                with localcontext() as context:
                    # 准备 context.prec，作为当前流程的中间状态或输出数据。
                    context.prec = 64
                    # 调用 round_money 获取 amount，供后续业务分支继续处理。
                    amount = round_money(fee * weight / total_weight, rounding_scale)
                # 准备 allocated，作为当前流程的中间状态或输出数据。
                allocated += amount
            # 调用 append 完成当前阶段的外部交互或状态处理。
            periods.append(
                RecognitionPeriod(
                    period_no=index,
                    period_start=left.astimezone(UTC),
                    period_end=right.astimezone(UTC),
                    recognition_base_amount=amount,
                    calculation_snapshot={
                        "method": "calendar_month_straight_line",
                        "proration_basis": (
                            "equal_calendar_months" if weight == Decimal("1") else "actual_service_days"
                        ),
                        "timezone": timezone_name,
                        "month_fraction_weight": format(weight, "f"),
                        "total_month_fraction_weight": format(total_weight, "f"),
                        "absorbs_rounding_difference": index == len(weights),
                    },
                )
            )
        # 根据 sum((item.recognition_base_amount for item in periods), ZERO) != fee 选择对应业务分支。
        if sum((item.recognition_base_amount for item in periods), ZERO) != fee:
            # 确认期间是财务控制边界，金额不闭合时不能把计划交给关账流程。
            raise CostingError("subscription_recognition_schedule_not_closed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(periods)

    # 业务意图：校验自定义确认期间：首尾贴合、无缝衔接、金额闭合。
    @staticmethod
    def validate_custom(
        periods: Sequence[RecognitionPeriod],
        *,
        cycle_start: datetime,
        cycle_end: datetime,
        base_fee_amount: Decimal,
    ) -> None:
        """校验自定义确认期间：首尾贴合、无缝衔接、金额闭合。"""
        # 调用 sorted 获取 ordered，供后续业务分支继续处理。
        ordered = sorted(periods, key=lambda item: item.period_no)
        # 自定义期间必须完整覆盖周期、彼此无缝且金额合计等于订阅费。
        if not ordered or ordered[0].period_start != cycle_start or ordered[-1].period_end != cycle_end:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("custom_cost_period_coverage_invalid")
        # 根据 any((left.period_end != right.period_start for left, right in zip(ordered, ordere… 选择对应业务分支。
        if any(left.period_end != right.period_start for left, right in pairwise(ordered)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("custom_cost_period_gap_or_overlap")
        # 根据 sum((item.recognition_base_amount for item in ordered), ZERO) != decimal_value(ba… 选择对应业务分支。
        if sum((item.recognition_base_amount for item in ordered), ZERO) != decimal_value(
            base_fee_amount, "base_fee_amount"
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("custom_cost_period_amount_not_closed")


# 业务意图：Confirm accruals and append only the net provider-statement difference.
class ReconciliationService:
    """
    Confirm accruals and append only the net provider-statement difference.

    确认计提并仅追加与上游账单的净差异分录。
    """

    # 业务意图：账单匹配：STATEMENT_ONLY 写全额；否则仅当本位币差额非 0 写调整。
    @staticmethod
    def match(
        *,
        enterprise_id: int,
        provider_account_id: int,
        statement_item_id: int,
        statement_settlement_amount: Decimal,
        fx: FxSnapshot,
        rounding_scale: int,
        matched_entry: CostEntryDraft | None,
        cost_version: CostVersionSnapshot,
        usage_record_id: int | None,
        occurred_at: datetime,
        approved_by_user_id: int,
    ) -> StatementMatchResult:
        """
        账单匹配：STATEMENT_ONLY 写全额；否则仅当本位币差额非 0 写调整。

        差异容忍：精确比较（无阈值），差额为 0 不写调整。
        """
        # 调用 decimal_value 获取 statement_amount，供后续业务分支继续处理。
        statement_amount = decimal_value(statement_settlement_amount, "statement_settlement_amount")
        # 账单先按冻结汇率换成本位币，后续差异只在本位币口径判断。
        statement_base = round_money(statement_amount * fx.rate, rounding_scale)
        # 根据 cost_version.pricing_strategy is PricingStrategy.STATEMENT_ONLY 选择对应业务分支。
        if cost_version.pricing_strategy is PricingStrategy.STATEMENT_ONLY:
            # 无合同计提可匹配时，statement-only 账单全额成为成本分录。
            entry = _entry(
                event=None,
                enterprise_id=enterprise_id,
                provider_account_id=provider_account_id,
                entry_type=EntryType.STATEMENT_USAGE,
                direction=Direction.DEBIT,
                settlement_amount=statement_amount,
                settlement_currency=fx.settlement_currency,
                fx=fx,
                base_amount=statement_base,
                calculation_snapshot={
                    "formula_version": "statement-only-v1",
                    "statement_item_id": statement_item_id,
                    "matched_to_usage": usage_record_id is not None,
                },
                recognition_basis="provider_statement",
                occurred_at=occurred_at,
                idempotency_key=f"statement:{statement_item_id}:full-cost",
                usage_record_id=usage_record_id,
                cost_version_id=cost_version.id,
                source_statement_item_id=statement_item_id,
                approved_by_user_id=approved_by_user_id,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return StatementMatchResult(
                statement_amount,
                statement_base,
                entry,
                "request" if usage_record_id is not None else "account",
            )
        # 根据 matched_entry is None 选择对应业务分支。
        if matched_entry is None:
            # 非 statement-only 必须有合同计提作为对照，避免账单重复确认全额成本。
            raise CostingError("contract_accrual_match_required")
        # 差异容忍度为 0：仅本位币差额非零时追加对账调整，不改写原计提
        difference = statement_base - matched_entry.signed_base_amount
        # 准备 adjustment，作为当前流程的中间状态或输出数据。
        adjustment = None
        # 根据 difference != ZERO 选择对应业务分支。
        if difference != ZERO:
            # 差额方向由本位币净差决定，原合同分录保持不可变并作为审计基准。
            adjustment = _entry(
                event=None,
                enterprise_id=enterprise_id,
                provider_account_id=provider_account_id,
                entry_type=EntryType.RECONCILIATION_ADJUSTMENT,
                direction=Direction.DEBIT if difference > ZERO else Direction.CREDIT,
                settlement_amount=abs(statement_amount - matched_entry.settlement_amount),
                settlement_currency=fx.settlement_currency,
                fx=fx,
                base_amount=abs(difference),
                calculation_snapshot={
                    "formula_version": "statement-net-difference-v1",
                    "statement_item_id": statement_item_id,
                    "contract_entry_payload_hash": matched_entry.payload_hash,
                    "statement_base_amount": format(statement_base, "f"),
                    "contract_base_amount": format(matched_entry.signed_base_amount, "f"),
                    "net_difference": format(difference, "f"),
                },
                recognition_basis="provider_statement",
                occurred_at=occurred_at,
                idempotency_key=f"statement:{statement_item_id}:net-adjustment",
                usage_record_id=usage_record_id,
                cost_version_id=cost_version.id,
                source_statement_item_id=statement_item_id,
                reason_code=UsageCostReasonCode.PROVIDER_STATEMENT_DIFFERENCE.value,
                approved_by_user_id=approved_by_user_id,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return StatementMatchResult(
            statement_amount,
            statement_base,
            adjustment,
            "request" if usage_record_id is not None else "account",
        )


# 业务意图：Aggregate immutable entries; control tables are intentionally not inputs.
class CostProjectionBuilder:
    """
    Aggregate immutable entries; control tables are intentionally not inputs.

    由不可变分录聚合投影；控制表不作为金额输入。
    """

    # 业务意图：分录净值合计。
    @staticmethod
    def recognized_total(entries: Iterable[CostEntryDraft]) -> Decimal:
        """分录净值合计。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sum((entry.signed_base_amount for entry in entries), ZERO)

    # 业务意图：按 usage_record_id 汇总已确认成本。
    @staticmethod
    def by_usage(entries: Iterable[CostEntryDraft]) -> dict[int, Decimal]:
        """按 usage_record_id 汇总已确认成本。"""
        # 调用 defaultdict 获取 totals，供后续业务分支继续处理。
        totals: defaultdict[int, Decimal] = defaultdict(lambda: ZERO)
        # 遍历 entries，逐项执行当前集合的处理逻辑。
        for entry in entries:
            # 根据 entry.usage_record_id is not None 选择对应业务分支。
            if entry.usage_record_id is not None:
                # idle、unallocated 等没有 usage 归属的控制分录不强行归入某条用量。
                totals[entry.usage_record_id] += entry.signed_base_amount
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return dict(totals)


# 业务意图：校验同一账户成本版本生效区间不重叠。
def ensure_non_overlapping_versions(versions: Sequence[CostVersionSnapshot]) -> None:
    """校验同一账户成本版本生效区间不重叠。"""
    # 调用 defaultdict 获取 grouped，供后续业务分支继续处理。
    grouped: defaultdict[int, list[CostVersionSnapshot]] = defaultdict(list)
    # 遍历 versions，逐项执行当前集合的处理逻辑。
    for version in versions:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        grouped[version.provider_account_id].append(version)
    # 遍历 grouped.values()，逐项执行当前集合的处理逻辑。
    for account_versions in grouped.values():
        # 只在同一供应商账户内按生效时间检查相邻版本，开放尾段与后续版本也算冲突。
        ordered = sorted(account_versions, key=lambda item: item.effective_from)
        # 遍历 pairwise(ordered)，逐项执行当前集合的处理逻辑。
        for left, right in pairwise(ordered):
            # 根据 left.effective_to is None or right.effective_from < left.effective_to 选择对应业务分支。
            if left.effective_to is None or right.effective_from < left.effective_to:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("provider_cost_version_effective_interval_overlap")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "CostProjectionBuilder",
    "PaygCostCalculator",
    "ReconciliationService",
    "SubscriptionAllocator",
    "SubscriptionBillingSchedule",
    "SubscriptionClosingService",
    "SubscriptionRecognitionSchedule",
    "ensure_non_overlapping_versions",
]
