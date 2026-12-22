"""Preview and apply authoritative bill totals without rewriting accruals."""

# 模块说明：实现 statement_settlement 的职责、边界和可观察行为。

# 装配 defaultdict 依赖，使 statement_settlement 使用标准接口完成其职责
from collections import defaultdict

# 装配 datetime 依赖，使 statement_settlement 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 statement_settlement 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 statement_settlement 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import _entry

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    CostingError,
    Direction,
    EntryType,
    FxSnapshot,
    as_utc,
    payload_digest,
    round_money,
)

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    EnterpriseFxRateVersion,
    ProviderAccountCostVersion,
    ProviderStatementItem,
    ReconciliationBatch,
    ReconciliationMatch,
    SubscriptionBillingCycle,
    UsageCostEntry,
    UsageCostProjection,
)

# 复用共享边界 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import SqlAlchemyCostingRepository, _entry_from_model

# 复用共享边界 app.domains.costing.schemas，避免在本模块复制其规则
from app.domains.costing.schemas import StatementSettlementCreate

# 复用共享边界 app.domains.costing.settlement_calculation，避免在本模块复制其规则
from app.domains.costing.settlement_calculation import allocate_control_total

# 无计提模式按冻结成本版本校验范围，不创建零金额占位分录。
from app.domains.costing.statement_only import statement_only_version

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now


# 业务意图：只允许已确认的现金账单证据，拒绝额度估值、显示合计与余额观察。
async def _statement(
    db: AsyncSession,
    batch: ReconciliationBatch,
    spec: StatementSettlementCreate,
) -> ProviderStatementItem:
    """只允许已确认的现金账单证据，拒绝额度估值、显示合计与余额观察。"""
    # 调用 get 获取 statement，供后续业务分支继续处理。
    statement = await db.get(ProviderStatementItem, spec.statement_item_id)
    # 根据 statement is None or (statement.enterprise_id, statement.batch_id, statement.prov… 选择对应业务分支。
    if statement is None or (
        statement.enterprise_id,
        statement.batch_id,
        statement.provider_id,
        statement.account_id,
    ) != (
        batch.enterprise_id,
        batch.id,
        batch.provider_id,
        batch.account_id,
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("statement_batch_account_mismatch")
    # 根据 (statement.period_start, statement.period_end) != (batch.period_start, batch.peri… 选择对应业务分支。
    if (statement.period_start, statement.period_end) != (batch.period_start, batch.period_end):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_statement_period_mismatch")
    # 根据 statement.evidence_quality != 'exact' or statement.confirmed_at is None or statem… 选择对应业务分支。
    if (
        statement.evidence_quality != "exact"
        or statement.confirmed_at is None
        or statement.upstream_amount is None
        or statement.upstream_amount < 0
        or not statement.source_reference
        or not statement.raw_hash
        or (statement.payload_redacted or {}).get("amount_basis") != "official_bill"
        or statement.item_kind not in {"usage", "charge"}
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_official_bill_required")
    # 根据 spec.subscription_cycle_id is not None and statement.item_kind != 'charge' 选择对应业务分支。
    if spec.subscription_cycle_id is not None and statement.item_kind != "charge":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_subscription_invoice_required")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return statement


# 业务意图：锁定账户、周期和对应分录，汇总整个账单周期，不能手选遗漏用量。
async def _scope_entries(
    db: AsyncSession,
    batch: ReconciliationBatch,
    spec: StatementSettlementCreate,
) -> tuple[list[UsageCostEntry], SubscriptionBillingCycle | None, list[dict[str, Any]]]:
    """锁定账户、周期和对应分录，汇总整个账单周期，不能手选遗漏用量。"""
    # 调用 scalar 获取 account，供后续业务分支继续处理。
    account = await db.scalar(
        select(ProviderAccount)
        .where(
            ProviderAccount.id == batch.account_id,
            ProviderAccount.enterprise_id == batch.enterprise_id,
            ProviderAccount.provider_id == batch.provider_id,
        )
        .with_for_update()
    )
    # 根据 account is None 选择对应业务分支。
    if account is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("statement_batch_account_mismatch")
    # 调用 where 获取 query，供后续业务分支继续处理。
    query = select(UsageCostEntry).where(
        UsageCostEntry.enterprise_id == batch.enterprise_id,
        UsageCostEntry.provider_account_id == batch.account_id,
    )
    # 准备 cycle，作为当前流程的中间状态或输出数据。
    cycle = None
    # 待官方账单的对象是分配目标，不是已经存在的成本分录。
    statement_targets: list[dict[str, Any]] = []
    # 根据 spec.subscription_cycle_id is not None 选择对应业务分支。
    if spec.subscription_cycle_id is not None:
        # 调用 scalar 获取 cycle，供后续业务分支继续处理。
        cycle = await db.scalar(
            select(SubscriptionBillingCycle)
            .where(
                SubscriptionBillingCycle.id == spec.subscription_cycle_id,
                SubscriptionBillingCycle.enterprise_id == batch.enterprise_id,
                SubscriptionBillingCycle.provider_account_id == batch.account_id,
            )
            .with_for_update()
        )
        # 根据 cycle is None or (cycle.period_start, cycle.period_end) != (batch.period_start, b… 选择对应业务分支。
        if cycle is None or (cycle.period_start, cycle.period_end) != (batch.period_start, batch.period_end):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_statement_period_mismatch")
        # 根据 cycle.status != 'closed' 选择对应业务分支。
        if cycle.status != "closed":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_subscription_close_required")
        # 根据 cycle.source_statement_item_id not in {None, spec.statement_item_id} 选择对应业务分支。
        if cycle.source_statement_item_id not in {None, spec.statement_item_id}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_usage_already_confirmed")
        # 调用 where 获取 query，供后续业务分支继续处理。
        query = query.where(UsageCostEntry.subscription_cycle_id == cycle.id)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 list 获取 usages，供后续业务分支继续处理。
        usages = list(
            (
                await db.scalars(
                    select(UsageRecord.id)
                    .join(
                        ProviderAttempt,
                        (
                            (ProviderAttempt.id == UsageRecord.provider_attempt_id)
                            & (ProviderAttempt.enterprise_id == UsageRecord.enterprise_id)
                        ),
                    )
                    .where(
                        UsageRecord.enterprise_id == batch.enterprise_id,
                        UsageRecord.provider_account_id == batch.account_id,
                        ProviderAttempt.dispatch_started_at >= batch.period_start,
                        ProviderAttempt.dispatch_started_at < batch.period_end,
                    )
                    .order_by(UsageRecord.id)
                )
            ).all()
        )
        # 调用 scalar 获取 unresolved，供后续业务分支继续处理。
        unresolved = await db.scalar(
            select(ProviderAttempt.id)
            .where(
                ProviderAttempt.enterprise_id == batch.enterprise_id,
                ProviderAttempt.account_id == batch.account_id,
                ProviderAttempt.dispatch_started_at >= batch.period_start,
                ProviderAttempt.dispatch_started_at < batch.period_end,
                ProviderAttempt.may_have_consumed.is_(True),
                ProviderAttempt.status.in_(("dispatching", "unknown_usage")),
            )
            .limit(1)
        )
        # 调用 list 获取 projections，供后续业务分支继续处理。
        projections = list(
            (
                await db.scalars(
                    select(UsageCostProjection)
                    .where(
                        UsageCostProjection.enterprise_id == batch.enterprise_id,
                        UsageCostProjection.usage_record_id.in_(usages),
                    )
                    .order_by(UsageCostProjection.usage_record_id)
                    .with_for_update()
                )
            ).all()
        )
        # 根据 unresolved is not None or len(projections) != len(usages) or any((row.costing_sta… 选择对应业务分支。
        # 只放行明确等待官方账单的 PAYG；缺版本、缺汇率等其他 pending 仍不可确认。
        pending = [row for row in projections if row.costing_status != "valued"]
        # 用 unresolved、any、len、projections、usages 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            unresolved is not None
            or len(projections) != len(usages)
            or any(row.cost_mode != "payg" for row in projections)
            or any(
                row.costing_status != "pending" or row.failure_code != "provider_statement_pending" for row in pending
            )
        ):
            # 终止 _scope_entries 此条失败路径，将异常交给调用方决定后续处理
            raise CostingError("reconciliation_costs_pending")
        # 逐轮处理 pending，使 _scope_entries 按声明的范围推进
        for projection in pending:
            # 以派发绑定为权威，重新验证企业、供应商、账户和账单期间。
            version = await statement_only_version(db, batch, usage_id=projection.usage_record_id)
            # 通过 statement_targets.append 维护 _scope_entries 的阶段集合，使后续成员处理基于最新状态
            statement_targets.append(
                {
                    "usage_record_id": projection.usage_record_id,
                    "cost_version_id": version.id,
                    "cost_version_no": version.version_no,
                    "settlement_currency": version.settlement_currency,
                }
            )
        # 依据 usages 区分处理路径，保证 _scope_entries 只执行适用分支
        if not usages:
            # 没有可归属用量的官方费用只能留在账户级，并要求唯一覆盖整个期间的已发布版本。
            versions = (
                await db.scalars(
                    select(ProviderAccountCostVersion.id).where(
                        ProviderAccountCostVersion.enterprise_id == batch.enterprise_id,
                        ProviderAccountCostVersion.provider_account_id == batch.account_id,
                        ProviderAccountCostVersion.cost_mode == "payg",
                        ProviderAccountCostVersion.pricing_strategy == "statement_only",
                        ProviderAccountCostVersion.status.in_(("active", "retired")),
                        ProviderAccountCostVersion.effective_from <= batch.period_start,
                        (ProviderAccountCostVersion.effective_to.is_(None))
                        | (ProviderAccountCostVersion.effective_to >= batch.period_end),
                    )
                )
            ).all()
            # 依据 len、versions 区分处理路径，保证 _scope_entries 只执行适用分支
            if len(versions) == 1:
                # 异步调用完成后保留 version，供 _scope_entries 后续步骤使用
                version = await statement_only_version(db, batch, usage_id=None, version_id=versions[0])
                # 通过 statement_targets.append 维护 _scope_entries 的阶段集合，使后续成员处理基于最新状态
                statement_targets.append(
                    {
                        "usage_record_id": None,
                        "cost_version_id": version.id,
                        "cost_version_no": version.version_no,
                        "settlement_currency": version.settlement_currency,
                    }
                )
        # 用 any、row.last_reconciliation_match_id、projections 守住此处前置约束，不满足合法路径时立即拒绝继续
        if any(row.last_reconciliation_match_id is not None for row in projections):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_usage_already_confirmed")
        # 调用 where 获取 query，供后续业务分支继续处理。
        query = query.where(UsageCostEntry.usage_record_id.in_(usages))
    # 调用 list 获取 entries，供后续业务分支继续处理。
    entries = list((await db.scalars(query.order_by(UsageCostEntry.id).with_for_update())).all())
    # 根据 not entries or any((row.recognition_basis == 'provider_statement' for row in entr… 选择对应业务分支。
    if (not entries and not statement_targets) or any(row.recognition_basis == "provider_statement" for row in entries):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_accrual_scope_mismatch")
    # 根据 cycle is None and any((row.subscription_cycle_id is not None for row in entries)) 选择对应业务分支。
    # 同一聚合账单不能混合有计提和无计提的权重；财务可用逐笔账单匹配分别确认。
    if entries and statement_targets:
        # 终止 _scope_entries 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_accrual_type_invalid")
    # 用 cycle、any、row.subscription_cycle_id、entries 守住此处前置约束，不满足合法路径时立即拒绝继续
    if cycle is None and any(row.subscription_cycle_id is not None for row in entries):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_accrual_type_invalid")
    # 根据 cycle is not None and sum((row.base_amount if row.direction == 'debit' else -row.… 选择对应业务分支。
    if (
        cycle is not None
        and sum(
            (row.base_amount if row.direction == "debit" else -row.base_amount for row in entries),
            Decimal(0),
        )
        != cycle.base_fee_amount
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_subscription_control_mismatch")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return entries, cycle, statement_targets


# 业务意图：同币种固定为一；跨币种采用明确发布的汇率或完全一致的冻结汇率。
async def _confirmed_fx(
    db: AsyncSession,
    batch: ReconciliationBatch,
    statement: ProviderStatementItem,
    spec: StatementSettlementCreate,
    entries: list[UsageCostEntry],
) -> FxSnapshot:
    """同币种固定为一；跨币种采用明确发布的汇率或完全一致的冻结汇率。"""
    # 上游已要求正式确认账单，时间缺失不能继续解析冻结汇率。
    assert statement.confirmed_at is not None
    # 准备 currencies，作为当前流程的中间状态或输出数据。
    # 官方账单缺少币种无法确定汇率，不允许使用企业默认币种猜测。
    if statement.currency is None:
        # 终止 _confirmed_fx 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_statement_currency_mismatch")
    # 依据 entries 区分处理路径，保证 _confirmed_fx 只执行适用分支
    if entries:
        # 已有计提仍沿用冻结币种和汇率规则。
        currencies = {(row.settlement_currency, row.base_currency) for row in entries}
        # 用 entries[索引].settlement_currency、statement.currency、len、currencie… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(currencies) != 1 or entries[0].settlement_currency != statement.currency:
            # 终止 _confirmed_fx 此条失败路径，将异常交给调用方决定后续处理
            raise CostingError("reconciliation_statement_currency_mismatch")
        # 保存 first 的阶段状态，供 _confirmed_fx 后续判断与输出复用
        first = _entry_from_model(entries[0]).draft.fx
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 官方账单首次定价没有派发计提汇率，使用确认时点有效的已发布汇率。
        enterprise = await db.get(Enterprise, batch.enterprise_id)
        # 用 enterprise 守住此处前置约束，不满足合法路径时立即拒绝继续
        if enterprise is None:
            # 终止 _confirmed_fx 此条失败路径，将异常交给调用方决定后续处理
            raise CostingError("enterprise_not_found")
        # 异步调用完成后保留 first，供 _confirmed_fx 后续步骤使用
        first = await SqlAlchemyCostingRepository(db).resolve_fx(
            enterprise_id=batch.enterprise_id,
            settlement_currency=statement.currency,
            base_currency=enterprise.base_currency,
            at=as_utc(spec.fx_effective_at or statement.confirmed_at),
        )
    # 依据 spec.fx_rate_version_id 区分处理路径，保证 _confirmed_fx 只执行适用分支
    if spec.fx_rate_version_id is None:
        # 根据 len({(row.fx_rate_to_base, row.fx_rate_version_id) for row in entries}) != 1 选择对应业务分支。
        if entries and len({(row.fx_rate_to_base, row.fx_rate_version_id) for row in entries}) != 1:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_fx_confirmation_required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return first
    # 调用 get 获取 version，供后续业务分支继续处理。
    version = await db.get(EnterpriseFxRateVersion, spec.fx_rate_version_id)
    # 调用 as_utc 获取 selected_at，供后续业务分支继续处理。
    selected_at = as_utc(spec.fx_effective_at or statement.confirmed_at)
    # 根据 version is None or version.enterprise_id != batch.enterprise_id or version.status… 选择对应业务分支。
    if (
        version is None
        or version.enterprise_id != batch.enterprise_id
        or version.status != "published"
        or (version.from_currency, version.to_currency) != (statement.currency, first.base_currency)
        or as_utc(version.effective_from) > selected_at
        or (version.effective_to is not None and as_utc(version.effective_to) <= selected_at)
        or first.settlement_currency == first.base_currency
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_fx_confirmation_required")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return FxSnapshot(
        version.from_currency,
        version.to_currency,
        version.rate,
        version.id,
        version.source_type,
        selected_at,
        "billing_confirmation_time",
    )


# 业务意图：计算可审阅且可重放的账单控制总额；不写分录或确认投影。
async def preview_statement_settlement(
    db: AsyncSession,
    batch: ReconciliationBatch,
    spec: StatementSettlementCreate,
) -> dict[str, Any]:
    """计算可审阅且可重放的账单控制总额；不写分录或确认投影。"""
    # 根据 batch.status in {'completed', 'cancelled'} 选择对应业务分支。
    if batch.status in {"completed", "cancelled"}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_batch_closed")
    # 根据 spec.difference_type == 'subscription_fixed_fee' and spec.subscription_cycle_id i… 选择对应业务分支。
    if (
        (spec.difference_type == "subscription_fixed_fee" and spec.subscription_cycle_id is None)
        or (spec.difference_type == "payg_statement" and spec.subscription_cycle_id is not None)
        or as_utc(batch.period_end) > utc_now()
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_settlement_scope_invalid")
    # 调用 _statement 获取 statement，供后续业务分支继续处理。
    statement = await _statement(db, batch, spec)
    # 调用 _scope_entries 获取 (entries, cycle)，供后续业务分支继续处理。
    entries, cycle, statement_targets = await _scope_entries(db, batch, spec)
    # 官方币种必须与每个冻结成本版本一致，不能借跨币种账单确认成本。
    if any(target["settlement_currency"] != statement.currency for target in statement_targets):
        # 终止 preview_statement_settlement 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_statement_currency_mismatch")
    # 调用 _confirmed_fx 获取 fx，供后续业务分支继续处理。
    fx = await _confirmed_fx(db, batch, statement, spec, entries)
    # 调用 defaultdict 获取 groups，供后续业务分支继续处理。
    groups: dict[tuple[Any, ...], list[UsageCostEntry]] = defaultdict(list)
    # 遍历 entries，逐项执行当前集合的处理逻辑。
    for row in entries:
        # 调用 append 完成当前阶段的外部交互或状态处理。
        groups[
            (row.usage_record_id, row.subscription_cost_period_id, row.fx_rate_version_id, row.fx_rate_to_base)
        ].append(row)
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines: list[dict[str, Any]] = []
    # 遍历 groups.values()，逐项执行当前集合的处理逻辑。
    for rows in groups.values():
        # 调用 append 完成当前阶段的外部交互或状态处理。
        lines.append(
            {
                "entry_ids": [row.id for row in rows],
                "entry_hashes": [row.payload_hash for row in rows],
                "usage_record_id": rows[0].usage_record_id,
                "subscription_cost_period_id": rows[0].subscription_cost_period_id,
                "original_base": sum(
                    (row.base_amount if row.direction == "debit" else -row.base_amount for row in rows), Decimal(0)
                ),
                "original_settlement": sum(
                    (row.settlement_amount if row.direction == "debit" else -row.settlement_amount for row in rows),
                    Decimal(0),
                ),
                "frozen_base_value": sum(
                    (
                        row.settlement_amount * row.fx_rate_to_base * (1 if row.direction == "debit" else -1)
                        for row in rows
                    ),
                    Decimal(0),
                ),
                "fallback_fx_rate": rows[0].fx_rate_to_base,
            }
        )
    # 调用 sum 获取 original_settlement，供后续业务分支继续处理。
    # 无计提分配沿用控制总额算法的零权重等分规则，计划明确暴露分配依据供确认。
    for statement_target in statement_targets:
        # 通过 lines.append 维护 preview_statement_settlement 的阶段集合，使后续成员处理基于最新状态
        lines.append(
            {
                **statement_target,
                "entry_ids": [],
                "entry_hashes": [],
                "subscription_cost_period_id": None,
                "original_base": Decimal(0),
                "original_settlement": Decimal(0),
                "frozen_base_value": Decimal(0),
                "fallback_fx_rate": fx.rate,
                "allocation_basis": "account_unallocated"
                if statement_target["usage_record_id"] is None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "equal_usage_share",
            }
        )
    # 经 sum 取得 original_settlement，供 preview_statement_settlement 后续步骤使用
    original_settlement = sum((row["original_settlement"] for row in lines), Decimal(0))
    # 调用 sum 获取 original_base，供后续业务分支继续处理。
    original_base = sum((row["original_base"] for row in lines), Decimal(0))
    # 根据 statement.upstream_amount is None 选择对应业务分支。
    if statement.upstream_amount is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_official_bill_required")
    # 调用 Decimal 获取 amount，供后续业务分支继续处理。
    amount = Decimal(statement.upstream_amount)
    # 根据 spec.difference_type == 'fx' and (spec.fx_rate_version_id is None or amount != or… 选择对应业务分支。
    if spec.difference_type == "fx" and (spec.fx_rate_version_id is None or amount != original_settlement):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_fx_only_amount_mismatch")
    # 调用 round_money 获取 target，供后续业务分支继续处理。
    target = round_money(amount * fx.rate, spec.base_rounding_scale)
    # 准备 weights，作为当前流程的中间状态或输出数据。
    weights = [row["original_base"] for row in lines] if cycle else [row["original_settlement"] for row in lines]
    # 调用 allocate_control_total 获取 native_parts，供后续业务分支继续处理。
    native_parts = allocate_control_total(amount, weights, scale=12)
    # 调用 allocate_control_total 获取 base_parts，供后续业务分支继续处理。
    base_parts = allocate_control_total(target, weights, scale=spec.base_rounding_scale)
    # 调用 round_money 获取 frozen_original，供后续业务分支继续处理。
    frozen_original = round_money(
        sum((line["frozen_base_value"] for line in lines), Decimal(0)), spec.base_rounding_scale
    )
    # 调用 round_money 获取 frozen_target，供后续业务分支继续处理。
    frozen_target = round_money(
        sum(
            (
                native
                * (
                    line["frozen_base_value"] / line["original_settlement"]
                    if line["original_settlement"] != 0
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else line["fallback_fx_rate"]
                )
                for line, native in zip(lines, native_parts, strict=True)
            ),
            Decimal(0),
        ),
        spec.base_rounding_scale,
    )
    # 遍历 zip(lines, native_parts, base_parts, strict=True)，逐项执行当前集合的处理逻辑。
    for line, native, base in zip(lines, native_parts, base_parts, strict=True):
        # 调用 update 完成当前阶段的外部交互或状态处理。
        line.update(confirmed_settlement=str(native), confirmed_base=str(base))
        # 调用 str 获取 line['original_base']，供后续业务分支继续处理。
        line["original_base"] = str(line["original_base"])
        # 调用 str 获取 line['original_settlement']，供后续业务分支继续处理。
        line["original_settlement"] = str(line["original_settlement"])
        # 调用 str 获取 line['frozen_base_value']，供后续业务分支继续处理。
        line["frozen_base_value"] = str(line["frozen_base_value"])
        # 调用 str 获取 line['fallback_fx_rate']，供后续业务分支继续处理。
        line["fallback_fx_rate"] = str(line["fallback_fx_rate"])
    # 准备 plan，作为当前流程的中间状态或输出数据。
    plan = {
        "formula_version": "statement-control-total-v1",
        "statement_item_id": statement.id,
        "statement_hash": statement.raw_hash,
        "source_reference": statement.source_reference,
        "subscription_cycle_id": cycle.id if cycle else None,
        "difference_type": spec.difference_type,
        "base_rounding_scale": spec.base_rounding_scale,
        "settlement_currency": fx.settlement_currency,
        "base_currency": fx.base_currency,
        "fx_rate": str(fx.rate),
        "fx_rate_version_id": fx.rate_version_id,
        "fx_effective_at": fx.selected_at.isoformat(),
        "original_settlement": str(original_settlement),
        "original_base": str(original_base),
        "confirmed_settlement": str(amount),
        "confirmed_base": str(target),
        "settlement_difference": str(amount - original_settlement),
        "base_currency_difference": str(target - original_base),
        "rounding_difference_base": str(frozen_original - original_base),
        "price_difference_base": str(frozen_target - frozen_original),
        "fx_difference_base": str(target - frozen_target),
        "remaining_base_difference": "0",
        "line_count": len(lines),
        "lines": lines,
    }
    # 调用 payload_digest 获取 plan['plan_hash']，供后续业务分支继续处理。
    plan["plan_hash"] = payload_digest(plan)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return plan


# 业务意图：核对已审阅快照后追加净差额，原币和本位币分别闭合，原计提保持不可变。
async def apply_statement_settlement(
    db: AsyncSession,
    batch: ReconciliationBatch,
    match: ReconciliationMatch,
    *,
    approved_by_user_id: int,
) -> int:
    """核对已审阅快照后追加净差额，原币和本位币分别闭合，原计提保持不可变。"""
    # 准备 evidence，作为当前流程的中间状态或输出数据。
    evidence = match.evidence_snapshot
    # 调用 model_validate 获取 spec，供后续业务分支继续处理。
    spec = StatementSettlementCreate.model_validate(evidence["settlement_spec"])
    # 根据 spec.statement_item_id != match.statement_item_id or spec.difference_type != matc… 选择对应业务分支。
    if spec.statement_item_id != match.statement_item_id or spec.difference_type != match.difference_type:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_plan_changed")
    # 调用 preview_statement_settlement 获取 plan，供后续业务分支继续处理。
    plan = await preview_statement_settlement(db, batch, spec)
    # 根据 evidence.get('settlement_plan', {}).get('plan_hash') != plan['plan_hash'] 选择对应业务分支。
    if evidence.get("settlement_plan", {}).get("plan_hash") != plan["plan_hash"]:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_plan_changed")
    # 调用 SqlAlchemyCostingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyCostingRepository(db)
    # 准备 count，作为当前流程的中间状态或输出数据。
    count = 0
    # 调用 defaultdict 获取 confirmed_usages，供后续业务分支继续处理。
    confirmed_usages: dict[int, Decimal] = defaultdict(Decimal)
    # 遍历 plan['lines']，逐项执行当前集合的处理逻辑。
    for line in plan["lines"]:
        # 调用 get_entry_by_id 获取 persisted，供后续业务分支继续处理。
        # 无计提计划直接追加官方全额成本，保留用量或账户归属与计划摘要。
        if not line["entry_ids"]:
            # 经 FxSnapshot 取得 fx，供 apply_statement_settlement 后续步骤使用
            fx = FxSnapshot(
                plan["settlement_currency"],
                plan["base_currency"],
                Decimal(plan["fx_rate"]),
                plan["fx_rate_version_id"],
                "provider_statement",
                as_utc(datetime.fromisoformat(plan["fx_effective_at"])),
            )
            # 等待 repository.append_entry 完成 apply_statement_settlement 此阶段的边界操作
            await repository.append_entry(
                _entry(
                    event=None,
                    enterprise_id=batch.enterprise_id,
                    provider_account_id=batch.account_id,
                    entry_type=EntryType.STATEMENT_USAGE,
                    direction=Direction.DEBIT,
                    settlement_amount=Decimal(line["confirmed_settlement"]),
                    settlement_currency=fx.settlement_currency,
                    fx=fx,
                    base_amount=Decimal(line["confirmed_base"]),
                    recognition_basis="provider_statement",
                    calculation_snapshot={
                        "formula_version": "statement-only-v1",
                        "plan_hash": plan["plan_hash"],
                        **line,
                    },
                    occurred_at=as_utc(match.matched_at),
                    idempotency_key=f"statement:{spec.statement_item_id}:usage:{line['usage_record_id']}:full-cost",
                    usage_record_id=line["usage_record_id"],
                    cost_version_id=line["cost_version_id"],
                    source_statement_item_id=spec.statement_item_id,
                    approved_by_user_id=approved_by_user_id,
                )
            )
            # 推进 count 的累计状态，让后续判定包含本轮处理结果
            count += 1
            # 依据 line 区分处理路径，保证 apply_statement_settlement 只执行适用分支
            if line["usage_record_id"] is not None:
                # 推进 confirmed_usages[line['usage_record_id']] 的累计状态，让后续判定包含本轮处理结果
                confirmed_usages[line["usage_record_id"]] += Decimal(line["confirmed_base"])
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 异步调用完成后保留 persisted，供 apply_statement_settlement 后续步骤使用
        persisted = await repository.get_entry_by_id(batch.enterprise_id, line["entry_ids"][0])
        # 根据 persisted is None 选择对应业务分支。
        if persisted is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_plan_changed")
        # 准备 original，作为当前流程的中间状态或输出数据。
        original = persisted.draft
        # 准备 native_difference，作为当前流程的中间状态或输出数据。
        native_difference = Decimal(line["confirmed_settlement"]) - Decimal(line["original_settlement"])
        # 准备 base_difference，作为当前流程的中间状态或输出数据。
        base_difference = Decimal(line["confirmed_base"]) - Decimal(line["original_base"])
        # 调用 FxSnapshot 获取 fx，供后续业务分支继续处理。
        fx = FxSnapshot(
            plan["settlement_currency"],
            plan["base_currency"],
            Decimal(plan["fx_rate"]),
            plan["fx_rate_version_id"],
            "provider_statement",
            as_utc(datetime.fromisoformat(plan["fx_effective_at"])),
        )
        # 原币费用差额按原冻结汇率入账；汇率重估和精度余差只作用于本位币。
        price_base = round_money(native_difference * original.fx.rate, spec.base_rounding_scale)
        # 遍历 (('price', native_difference, price_base, original.fx), ('fx_and_precis…，逐项执行当前集合的处理逻辑。
        for dimension, native, base, entry_fx in (
            ("price", native_difference, price_base, original.fx),
            ("fx_and_precision", Decimal(0), base_difference - price_base, fx),
        ):
            # 准备 difference，作为当前流程的中间状态或输出数据。
            difference = native or base
            # 根据 difference == 0 选择对应业务分支。
            if difference == 0:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 append_entry 完成当前阶段的外部交互或状态处理。
            await repository.append_entry(
                _entry(
                    event=None,
                    enterprise_id=batch.enterprise_id,
                    provider_account_id=batch.account_id,
                    entry_type=EntryType.RECONCILIATION_ADJUSTMENT,
                    direction=Direction.DEBIT if difference > 0 else Direction.CREDIT,
                    settlement_amount=abs(native),
                    settlement_currency=entry_fx.settlement_currency,
                    fx=entry_fx,
                    base_amount=abs(base),
                    calculation_snapshot={
                        "formula_version": plan["formula_version"],
                        "plan_hash": plan["plan_hash"],
                        "dimension": dimension,
                        "difference_type": spec.difference_type,
                        **line,
                    },
                    recognition_basis="provider_statement",
                    occurred_at=as_utc(match.matched_at),
                    idempotency_key=f"statement:{spec.statement_item_id}:{line['entry_ids'][0]}:{dimension}",
                    usage_record_id=line["usage_record_id"],
                    cost_version_id=original.cost_version_id,
                    subscription_cycle_id=plan["subscription_cycle_id"],
                    subscription_cost_period_id=line["subscription_cost_period_id"],
                    source_statement_item_id=spec.statement_item_id,
                    reason_code="provider_statement_difference",
                    approved_by_user_id=approved_by_user_id,
                )
            )
            # 准备 count，作为当前流程的中间状态或输出数据。
            count += 1
        # 根据 line['usage_record_id'] is not None 选择对应业务分支。
        if line["usage_record_id"] is not None:
            # 调用 Decimal 获取 confirmed_usages[line['usage_record_id']]，供后续业务分支继续处理。
            confirmed_usages[line["usage_record_id"]] += Decimal(line["confirmed_base"])
    # 遍历 sorted(confirmed_usages.items())，逐项执行当前集合的处理逻辑。
    for usage_id, confirmed in sorted(confirmed_usages.items()):
        # 调用 confirm_usage_statement 完成当前阶段的外部交互或状态处理。
        await repository.confirm_usage_statement(
            batch.enterprise_id, usage_id, match_id=match.id, confirmed_base_amount=confirmed
        )
        # 调用 rebuild_usage_projection 完成当前阶段的外部交互或状态处理。
        await repository.rebuild_usage_projection(batch.enterprise_id, usage_id)
        # 调用 scalar 获取 request_id，供后续业务分支继续处理。
        request_id = await db.scalar(
            select(UsageRecord.request_id).where(
                UsageRecord.enterprise_id == batch.enterprise_id,
                UsageRecord.id == usage_id,
            )
        )
        # 根据 request_id 选择对应业务分支。
        if request_id:
            # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
            await repository.rebuild_request_projection(batch.enterprise_id, request_id, at=utc_now())
    # 调用 flush 完成当前阶段的外部交互或状态处理。
    await db.flush()
    # 准备 entry_ids，作为当前流程的中间状态或输出数据。
    entry_ids = [entry_id for line in plan["lines"] for entry_id in line["entry_ids"]]
    # 调用 list 获取 booked，供后续业务分支继续处理。
    booked = list(
        (
            await db.scalars(
                select(UsageCostEntry).where(
                    UsageCostEntry.enterprise_id == batch.enterprise_id,
                    UsageCostEntry.provider_account_id == batch.account_id,
                    (UsageCostEntry.id.in_(entry_ids))
                    | (UsageCostEntry.source_statement_item_id == spec.statement_item_id),
                )
            )
        ).all()
    )
    # 遍历 (('base_amount', 'confirmed_base'), ('settlement_amount', 'confirmed_se…，逐项执行当前集合的处理逻辑。
    for field, control in (("base_amount", "confirmed_base"), ("settlement_amount", "confirmed_settlement")):
        # 调用 sum 获取 actual，供后续业务分支继续处理。
        actual = sum((getattr(row, field) * (1 if row.direction == "debit" else -1) for row in booked), Decimal(0))
        # 根据 actual != Decimal(plan[control]) 选择对应业务分支。
        if actual != Decimal(plan[control]):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_allocation_invalid")
    # 根据 plan['subscription_cycle_id'] is not None 选择对应业务分支。
    if plan["subscription_cycle_id"] is not None:
        # 调用 get 获取 cycle，供后续业务分支继续处理。
        cycle = await db.get(SubscriptionBillingCycle, plan["subscription_cycle_id"])
        # 根据 cycle is None 选择对应业务分支。
        if cycle is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_plan_changed")
        # 准备 cycle.source_statement_item_id，作为当前流程的中间状态或输出数据。
        cycle.source_statement_item_id = spec.statement_item_id
        # 准备 cycle.version，作为当前流程的中间状态或输出数据。
        cycle.version += 1
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return count
