"""Apply confirmed statement differences atomically to the immutable cost ledger."""

# 模块说明：实现 reconciliation_mutations 的职责、边界和可观察行为。

# 装配 Decimal 依赖，使 reconciliation_mutations 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import UsageRecord

# 复用共享边界 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import ReconciliationService

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError, CostMode, Direction, EntryType, as_utc

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderStatementItem, ReconciliationBatch, ReconciliationMatch

# 复用共享边界 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import SqlAlchemyCostingRepository

# 无预估分录的账单确认复用官方证据校验，金额仍只进入不可变台账。
from app.domains.costing.schemas import StatementSettlementCreate

# 复用共享边界 app.domains.costing.statement_only，避免在本模块复制其规则
from app.domains.costing.statement_only import statement_only_version

# 复用共享边界 app.domains.costing.statement_settlement，避免在本模块复制其规则
from app.domains.costing.statement_settlement import _statement, apply_statement_settlement

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime, utc_now


# 业务意图：追加逐笔或完整账单控制总额的净差额；调用方持有批次锁并负责提交。
async def apply_statement_adjustments(
    db: AsyncSession,
    batch: ReconciliationBatch,
    *,
    approved_by_user_id: int,
) -> None:
    """追加逐笔或完整账单控制总额的净差额；调用方持有批次锁并负责提交。"""
    # 根据 batch.status == 'completed' 选择对应业务分支。
    if batch.status == "completed":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 根据 batch.status == 'cancelled' 选择对应业务分支。
    if batch.status == "cancelled":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_batch_closed")
    # 调用 get 获取 enterprise，供后续业务分支继续处理。
    enterprise = await db.get(Enterprise, batch.enterprise_id)
    # 根据 enterprise is None 选择对应业务分支。
    if enterprise is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("enterprise_not_found")
    # 调用 list 获取 matches，供后续业务分支继续处理。
    matches = list(
        (
            await db.execute(
                select(ReconciliationMatch)
                .where(
                    ReconciliationMatch.enterprise_id == batch.enterprise_id,
                    ReconciliationMatch.batch_id == batch.id,
                )
                .order_by(ReconciliationMatch.id)
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    # 准备 superseded，作为当前流程的中间状态或输出数据。
    superseded = {row.supersedes_match_id for row in matches if row.supersedes_match_id is not None}
    # 准备 active，作为当前流程的中间状态或输出数据。
    active = [row for row in matches if row.id not in superseded and row.status not in {"rejected", "superseded"}]
    # 根据 not active or any((row.status != 'confirmed' or row.match_quality != 'exact' for… 选择对应业务分支。
    if not active or any(row.status != "confirmed" or row.match_quality != "exact" for row in active):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_confirmed_matches_required")
    # 同一账单不能在一个批次里重复匹配，避免并发/重复确认形成额外分录。
    if len({row.statement_item_id for row in active}) != len(active):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_duplicate_statement_match")
    # 调用 set 获取 statement_ids，供后续业务分支继续处理。
    statement_ids = set(
        (
            await db.execute(
                select(ProviderStatementItem.id).where(
                    ProviderStatementItem.enterprise_id == batch.enterprise_id,
                    ProviderStatementItem.batch_id == batch.id,
                )
            )
        )
        .scalars()
        .all()
    )
    # 根据 statement_ids != {row.statement_item_id for row in active} 选择对应业务分支。
    if statement_ids != {row.statement_item_id for row in active}:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise CostingError("reconciliation_unmatched_statements")
    # 调用 SqlAlchemyCostingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyCostingRepository(db)
    # 准备 adjustment_count，作为当前流程的中间状态或输出数据。
    adjustment_count = 0
    # 遍历 active，逐项执行当前集合的处理逻辑。
    for match in active:
        # 调用 get 获取 statement，供后续业务分支继续处理。
        statement = await db.get(ProviderStatementItem, match.statement_item_id)
        # 根据 statement is None or (statement.enterprise_id, statement.batch_id, statement.prov… 选择对应业务分支。
        if statement is None or (
            statement.enterprise_id,
            statement.batch_id,
            statement.provider_id,
            statement.account_id,
        ) != (batch.enterprise_id, batch.id, batch.provider_id, batch.account_id):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("statement_batch_account_mismatch")
        # 根据 statement.evidence_quality != 'exact' or statement.confirmed_at is None or statem… 选择对应业务分支。
        if statement.evidence_quality != "exact" or statement.confirmed_at is None or statement.upstream_amount is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_statement_not_confirmed")
        # 根据 'settlement_spec' in (match.evidence_snapshot or {}) 选择对应业务分支。
        if "settlement_spec" in (match.evidence_snapshot or {}):
            # 调用 apply_statement_settlement 获取 adjustment_count，供后续业务分支继续处理。
            adjustment_count += await apply_statement_settlement(
                db,
                batch,
                match,
                approved_by_user_id=approved_by_user_id,
            )
            # 根据当前条件调整循环控制流。
            continue
        # 旧逐笔入口保持冻结精度；汇总和订阅需要经过账单预览与确认入口。
        # statement_only 的合法路径没有预估分录，不能再要求一个虚假的零成本占位。
        if match.usage_cost_entry_id is None and match.difference_type in {"payg_statement", "unallocated"}:
            # 推进 adjustment_count 的累计状态，让后续判定包含本轮处理结果
            adjustment_count += await _apply_statement_only(db, batch, match, enterprise, approved_by_user_id)
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 用 match.difference_type、match.usage_cost_entry_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        if match.difference_type != "payg_statement" or match.usage_cost_entry_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_adjustment_kind_unsupported")
        # 调用 get_entry_by_id 获取 persisted，供后续业务分支继续处理。
        persisted = await repository.get_entry_by_id(batch.enterprise_id, match.usage_cost_entry_id)
        # 准备 entry，作为当前流程的中间状态或输出数据。
        entry = persisted.draft if persisted is not None else None
        # 根据 entry is None or entry.provider_account_id != batch.account_id or entry.usage_rec… 选择对应业务分支。
        if (
            entry is None
            or entry.provider_account_id != batch.account_id
            or entry.usage_record_id != match.usage_record_id
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_accrual_scope_mismatch")
        # 根据 entry.usage_record_id is None or match.allocation_scope != 'request' 选择对应业务分支。
        if entry.usage_record_id is None or match.allocation_scope != "request":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_adjustment_kind_unsupported")
        # 根据 entry.entry_type is not EntryType.PAYG_USAGE or entry.direction is not Direction.… 选择对应业务分支。
        if entry.entry_type is not EntryType.PAYG_USAGE or entry.direction is not Direction.DEBIT:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_accrual_type_invalid")
        # 根据 entry.cost_version_id is None 选择对应业务分支。
        if entry.cost_version_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_cost_version_mismatch")
        # 调用 get_version_by_id 获取 version，供后续业务分支继续处理。
        version = await repository.get_version_by_id(batch.enterprise_id, entry.cost_version_id)
        # 根据 version is None or version.provider_account_id != batch.account_id or version.cos… 选择对应业务分支。
        if version is None or version.provider_account_id != batch.account_id or version.cost_mode is not CostMode.PAYG:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_cost_version_mismatch")
        # 根据 statement.currency != entry.settlement_currency 选择对应业务分支。
        if statement.currency != entry.settlement_currency:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_statement_currency_mismatch")
        # 使用原计提的冻结 FX 和精度，重放不会因后来修改企业设置而产生不同差额。
        result = ReconciliationService.match(
            enterprise_id=batch.enterprise_id,
            provider_account_id=batch.account_id,
            statement_item_id=statement.id,
            statement_settlement_amount=Decimal(statement.upstream_amount),
            fx=entry.fx,
            rounding_scale=int(entry.calculation_snapshot.get("rounding_scale", enterprise.cost_rounding_scale)),
            matched_entry=entry,
            cost_version=version,
            usage_record_id=entry.usage_record_id,
            occurred_at=match.matched_at,
            approved_by_user_id=approved_by_user_id,
        )
        # 调用 get 获取 expected_difference，供后续业务分支继续处理。
        expected_difference = (match.evidence_snapshot or {}).get("base_currency_difference")
        # 准备 difference，作为当前流程的中间状态或输出数据。
        difference = result.confirmed_base_amount - entry.signed_base_amount
        # 根据 expected_difference is not None and Decimal(str(expected_difference)) != differen… 选择对应业务分支。
        if expected_difference is not None and Decimal(str(expected_difference)) != difference:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_confirmed_difference_mismatch")
        # 零差额也必须确认投影；跨批次争用同一用量时先取锁再追加分录。
        await repository.confirm_usage_statement(
            batch.enterprise_id,
            entry.usage_record_id,
            match_id=match.id,
            confirmed_base_amount=result.confirmed_base_amount,
        )
        # 根据 result.adjustment is not None 选择对应业务分支。
        if result.adjustment is not None:
            # 调用 append_entry 完成当前阶段的外部交互或状态处理。
            await repository.append_entry(result.adjustment)
            # 准备 adjustment_count，作为当前流程的中间状态或输出数据。
            adjustment_count += 1
        # 调用 rebuild_usage_projection 完成当前阶段的外部交互或状态处理。
        await repository.rebuild_usage_projection(batch.enterprise_id, entry.usage_record_id)
        # 调用 scalar 获取 request_id，供后续业务分支继续处理。
        request_id = await db.scalar(
            select(UsageRecord.request_id).where(
                UsageRecord.enterprise_id == batch.enterprise_id,
                UsageRecord.id == entry.usage_record_id,
            )
        )
        # 根据 request_id 选择对应业务分支。
        if request_id:
            # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
            await repository.rebuild_request_projection(batch.enterprise_id, request_id, at=utc_now())
    # 调用 len 获取 batch.input_record_count，供后续业务分支继续处理。
    batch.input_record_count = len(statement_ids)
    # 调用 len 获取 batch.matched_record_count，供后续业务分支继续处理。
    batch.matched_record_count = len(active)
    # 准备 batch.adjustment_record_count，作为当前流程的中间状态或输出数据。
    batch.adjustment_record_count = adjustment_count
    # 准备 batch.status，作为当前流程的中间状态或输出数据。
    batch.status = "completed"
    # 调用 db_datetime 获取 batch.completed_at，供后续业务分支继续处理。
    batch.completed_at = db_datetime(utc_now())
    # 准备 batch.version，作为当前流程的中间状态或输出数据。
    batch.version += 1


async def _apply_statement_only(
    db: AsyncSession,
    batch: ReconciliationBatch,
    match: ReconciliationMatch,
    enterprise: Enterprise,
    approved_by_user_id: int,
) -> int:
    """Confirm one official bill against a frozen usage or as an explicit unallocated account cost."""
    # Allocation scope must agree with the presence of a request; account totals are never silently assigned to one.
    if (match.usage_record_id is None and match.allocation_scope != "account") or (
        match.usage_record_id is not None and match.allocation_scope != "request"
    ):
        # 终止 _apply_statement_only 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_adjustment_kind_unsupported")
    # 异步调用完成后保留 statement，供 _apply_statement_only 后续步骤使用
    statement = await _statement(
        db,
        batch,
        StatementSettlementCreate(
            statement_item_id=match.statement_item_id,
            difference_type="payg_statement",
        ),
    )
    # 官方证据校验已保证金额和币种完整；显式收窄类型以免后续误用可空字段。
    assert statement.currency is not None and statement.upstream_amount is not None
    # 异步调用完成后保留 version，供 _apply_statement_only 后续步骤使用
    version = await statement_only_version(
        db,
        batch,
        usage_id=match.usage_record_id,
        version_id=(match.evidence_snapshot or {}).get("cost_version_id"),
    )
    # Use official bill currency and the published FX effective at confirmation, not a submitted numeric exchange rate.
    if statement.currency != version.settlement_currency:
        # 终止 _apply_statement_only 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_statement_currency_mismatch")
    # 正式账单验证已要求确认时间；明确该不变量供汇率边界使用。
    assert statement.confirmed_at is not None
    # 经 SqlAlchemyCostingRepository 取得 repository，供 _apply_statement_only 后续步骤使用
    repository = SqlAlchemyCostingRepository(db)
    # 异步调用完成后保留 fx，供 _apply_statement_only 后续步骤使用
    fx = await repository.resolve_fx(
        enterprise_id=batch.enterprise_id,
        settlement_currency=statement.currency,
        base_currency=enterprise.base_currency,
        at=as_utc(statement.confirmed_at),
    )
    # 经 ReconciliationService.match 取得 result，供 _apply_statement_only 后续步骤使用
    result = ReconciliationService.match(
        enterprise_id=batch.enterprise_id,
        provider_account_id=batch.account_id,
        statement_item_id=statement.id,
        statement_settlement_amount=Decimal(statement.upstream_amount),
        fx=fx,
        rounding_scale=enterprise.cost_rounding_scale,
        matched_entry=None,
        cost_version=version,
        usage_record_id=match.usage_record_id,
        occurred_at=as_utc(match.matched_at),
        approved_by_user_id=approved_by_user_id,
    )
    # If a reviewer supplied an expected difference, reject any changed currency/amount plan before writing.
    expected = (match.evidence_snapshot or {}).get("base_currency_difference")
    # 用 expected、result.confirmed_base_amount、Decimal、str 守住此处前置约束，不满足合法路径时立即拒绝继续
    if expected is not None and Decimal(str(expected)) != result.confirmed_base_amount:
        # 终止 _apply_statement_only 此条失败路径，将异常交给调用方决定后续处理
        raise CostingError("reconciliation_confirmed_difference_mismatch")
    # 依据 match.usage_record_id 区分处理路径，保证 _apply_statement_only 只执行适用分支
    if match.usage_record_id is not None:
        # 等待 repository.confirm_usage_statement 完成 _apply_statement_only 此阶段的边界操作
        await repository.confirm_usage_statement(
            batch.enterprise_id,
            match.usage_record_id,
            match_id=match.id,
            confirmed_base_amount=result.confirmed_base_amount,
        )
    # Full bill entries use the statement's deterministic key; the batch transaction owns all side effects.
    if result.adjustment is not None:
        # 等待 repository.append_entry 完成 _apply_statement_only 此阶段的边界操作
        await repository.append_entry(result.adjustment)
    # 依据 match.usage_record_id 区分处理路径，保证 _apply_statement_only 只执行适用分支
    if match.usage_record_id is not None:
        # 等待 repository.rebuild_usage_projection 完成 _apply_statement_only 此阶段的边界操作
        await repository.rebuild_usage_projection(batch.enterprise_id, match.usage_record_id)
        # 异步调用完成后保留 usage，供 _apply_statement_only 后续步骤使用
        usage = await db.get(UsageRecord, match.usage_record_id)
        # 不可变事实在确认期间必须仍然存在，否则让整个批次回滚。
        if usage is None:
            # 终止 _apply_statement_only 此条失败路径，将异常交给调用方决定后续处理
            raise CostingError("reconciliation_accrual_scope_mismatch")
        # 等待 repository.rebuild_request_projection 完成 _apply_statement_only 此阶段的边界操作
        await repository.rebuild_request_projection(batch.enterprise_id, usage.request_id, at=utc_now())
    # 将 int、result.adjustment 交还调用方，作为 _apply_statement_only 的处理结果
    return int(result.adjustment is not None)
