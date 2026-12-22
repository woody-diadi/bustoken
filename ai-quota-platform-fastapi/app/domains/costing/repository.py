"""SQLAlchemy persistence for the immutable actual-cost ledger and projections.

实际成本不可变台账与投影的 SQLAlchemy 持久化实现。

写入只追加成本分录；投影由分录重算，不作为正式金额来源。
"""

# 模块说明：实现 repository 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 repository 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 repository 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 repository 使用标准接口完成其职责
from decimal import Decimal

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import case, func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.contracts import canonical_digest
from app.domains.accounting.models import OutboxEvent, ProviderAttempt, UsageRecord

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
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
    SubscriptionCloseUnit,
    SubscriptionUsage,
    UsageValuedEvent,
)

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    EnterpriseFxRateVersion,
    ProviderAccountCostRateLine,
    ProviderAccountCostVersion,
    RequestCostProjection,
    SubscriptionBillingCycle,
    SubscriptionCostPeriod,
    UsageCostEntry,
    UsageCostProjection,
)

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as _db_time
from app.utils.time_utils import utc_naive_now


# 业务意图：将 DB/输入时间规范为 aware UTC。
def _utc_time(value: datetime) -> datetime:
    """将 DB/输入时间规范为 aware UTC。"""
    # 历史数据库字段是 naive UTC，读取时补回时区后再参与跨来源比较。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：单次用量计价所需的冻结上下文（版本、汇率、维度费率、企业精度）。
@dataclass(frozen=True)
class UsageCostContext:
    """单次用量计价所需的冻结上下文（版本、汇率、维度费率、企业精度）。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 rounding_scale，作为当前流程的中间状态或输出数据。
    rounding_scale: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 account_scope，作为当前流程的中间状态或输出数据。
    account_scope: str
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str
    # 准备 dispatch_started_at，作为当前流程的中间状态或输出数据。
    dispatch_started_at: datetime
    # 准备 cost_version，作为当前流程的中间状态或输出数据。
    cost_version: CostVersionSnapshot | None
    # 准备 fx，作为当前流程的中间状态或输出数据。
    fx: FxSnapshot | None
    # 准备 rate_lines，作为当前流程的中间状态或输出数据。
    rate_lines: tuple[DimensionRate, ...]
    # 准备 reversal_target_usage_record_id，作为当前流程的中间状态或输出数据。
    reversal_target_usage_record_id: int | None = None


# 业务意图：已落库的成本分录视图（id + entry_id + draft）。
@dataclass(frozen=True)
class PersistedCostEntry:
    """已落库的成本分录视图（id + entry_id + draft）。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 entry_id，作为当前流程的中间状态或输出数据。
    entry_id: str
    # 准备 draft，作为当前流程的中间状态或输出数据。
    draft: CostEntryDraft


# 业务意图：ORM 成本版本 → CostVersionSnapshot。
def _version(model: ProviderAccountCostVersion) -> CostVersionSnapshot:
    """ORM 成本版本 → CostVersionSnapshot。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CostVersionSnapshot(
        id=int(model.id),
        enterprise_id=int(model.enterprise_id),
        provider_account_id=int(model.provider_account_id),
        version_no=int(model.version_no),
        cost_mode=CostMode(model.cost_mode),
        pricing_strategy=(PricingStrategy(model.pricing_strategy) if model.pricing_strategy else None),
        settlement_currency=model.settlement_currency,
        formula_version=model.formula_version,
        effective_from=_utc_time(model.effective_from),
        effective_to=_utc_time(model.effective_to) if model.effective_to else None,
        minimum_charge=Decimal(model.minimum_charge or 0),
        subscription_fee_amount=(
            Decimal(model.subscription_fee_amount) if model.subscription_fee_amount is not None else None
        ),
        recognition_method=model.recognition_method,
    )


# 业务意图：ORM 分录 → PersistedCostEntry（汇率取自行字段，selected_at 回落快照）。
def _entry_from_model(model: UsageCostEntry) -> PersistedCostEntry:
    """Read the frozen FX timestamp for PAYG and the entry time for other cost events."""
    # 调用 dict 获取 snapshot，供后续业务分支继续处理。
    snapshot = dict(model.calculation_snapshot)
    # 调用 dict 获取 fx_data，供后续业务分支继续处理。
    fx_data = dict(snapshot.get("fx") or {})
    # 准备 selected_at_raw，作为当前流程的中间状态或输出数据。
    selected_at_raw = fx_data.get("selected_at") or model.occurred_at
    selected_at = (
        datetime.fromisoformat(selected_at_raw) if isinstance(selected_at_raw, str) else _utc_time(selected_at_raw)
    )
    # 调用 FxSnapshot 获取 fx，供后续业务分支继续处理。
    fx = FxSnapshot(
        model.settlement_currency,
        model.base_currency,
        Decimal(model.fx_rate_to_base),
        int(model.fx_rate_version_id) if model.fx_rate_version_id is not None else None,
        "frozen_entry",
        selected_at,
        str(fx_data.get("reason_code") or "frozen_entry"),
    )
    # 调用 CostEntryDraft 获取 draft，供后续业务分支继续处理。
    draft = CostEntryDraft(
        enterprise_id=int(model.enterprise_id),
        provider_account_id=int(model.provider_account_id),
        entry_type=EntryType(model.entry_type),
        direction=Direction(model.direction),
        settlement_amount=Decimal(model.settlement_amount),
        settlement_currency=model.settlement_currency,
        fx=fx,
        base_amount=Decimal(model.base_amount),
        base_currency=model.base_currency,
        calculation_snapshot=snapshot,
        recognition_basis=model.recognition_basis,
        occurred_at=_utc_time(model.occurred_at),
        idempotency_key=model.idempotency_key,
        payload_hash=model.payload_hash,
        usage_record_id=int(model.usage_record_id) if model.usage_record_id else None,
        cost_version_id=int(model.cost_version_id) if model.cost_version_id else None,
        subscription_cycle_id=(int(model.subscription_cycle_id) if model.subscription_cycle_id else None),
        subscription_cost_period_id=(
            int(model.subscription_cost_period_id) if model.subscription_cost_period_id else None
        ),
        quota_eq_amount=Decimal(model.quota_eq_amount) if model.quota_eq_amount is not None else None,
        source_statement_item_id=(int(model.source_statement_item_id) if model.source_statement_item_id else None),
        reversal_of_id=int(model.reversal_of_id) if model.reversal_of_id else None,
        reason_code=model.reason_code,
        approved_by_user_id=(int(model.approved_by_user_id) if model.approved_by_user_id else None),
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return PersistedCostEntry(int(model.id), model.entry_id, draft)


# 业务意图：实际成本台账/投影/订阅关账的 SQLAlchemy 仓储。
class SqlAlchemyCostingRepository:
    """实际成本台账/投影/订阅关账的 SQLAlchemy 仓储。"""

    # 业务意图：绑定当前 AsyncSession。
    def __init__(self, session: AsyncSession) -> None:
        """绑定当前 AsyncSession。"""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session
        self._posting_transaction: object | None = None
        self._posting_hours: set[tuple[int, datetime]] = set()

    def _queue_posting_hour(self, entry: UsageCostEntry) -> None:
        """Schedule one refresh per hour in this transaction, including a close with no usage event."""
        transaction = self._session.get_nested_transaction() or self._session.get_transaction()
        if transaction is not self._posting_transaction:
            self._posting_hours.clear()
            self._posting_transaction = transaction
        hour = entry.occurred_at.replace(minute=0, second=0, microsecond=0)
        key = entry.enterprise_id, hour
        if key in self._posting_hours:
            return
        payload = {"enterprise_id": entry.enterprise_id, "posting_hour": hour.isoformat()}
        created = utc_naive_now()
        self._session.add(
            OutboxEvent(
                enterprise_id=entry.enterprise_id,
                event_type="cost_posted",
                event_id="posted-" + entry.entry_id,
                aggregate_type="usage_cost_entry",
                aggregate_id=str(entry.id),
                payload=payload,
                payload_hash=canonical_digest(payload),
                occurred_at=created,
                available_at=created,
            )
        )
        self._posting_hours.add(key)

    async def get_entry_by_id(self, enterprise_id: int, entry_id: int) -> PersistedCostEntry | None:
        """按租户读取不可变分录，供人工确认的账单匹配引用。"""
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await self._session.scalar(
            select(UsageCostEntry).where(
                UsageCostEntry.enterprise_id == enterprise_id,
                UsageCostEntry.id == entry_id,
            )
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _entry_from_model(row) if row is not None else None

    # 业务意图：读取历史合同快照；退休版本仍可用于历史对账。
    async def get_version_by_id(self, enterprise_id: int, version_id: int) -> CostVersionSnapshot | None:
        """读取历史合同快照；退休版本仍可用于历史对账。"""
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await self._session.scalar(
            select(ProviderAccountCostVersion).where(
                ProviderAccountCostVersion.enterprise_id == enterprise_id,
                ProviderAccountCostVersion.id == version_id,
            )
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _version(row) if row is not None else None

    # 业务意图：按 usage_record 装载计价上下文。
    async def load_context(self, event: UsageValuedEvent) -> UsageCostContext:
        """
        按 usage_record 装载计价上下文。

        优先使用 attempt 冻结的 cost_version_id；汇率按 dispatch_started_at 解析。
        """
        # 调用 one_or_none 获取 row，供后续业务分支继续处理。
        row = (
            await self._session.execute(
                select(UsageRecord, ProviderAttempt, ProviderAccount, Enterprise)
                .join(
                    ProviderAttempt,
                    (ProviderAttempt.enterprise_id == UsageRecord.enterprise_id)
                    & (ProviderAttempt.id == UsageRecord.provider_attempt_id),
                )
                .join(ProviderAccount, ProviderAccount.id == UsageRecord.provider_account_id)
                .join(Enterprise, Enterprise.id == UsageRecord.enterprise_id)
                .where(
                    UsageRecord.enterprise_id == event.enterprise_id,
                    UsageRecord.id == event.usage_record_id,
                )
            )
        ).one_or_none()
        # usage 与 attempt 必须同属事件企业，缺失时让 outbox consumer 走可重试路径。
        if row is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("usage_cost_context_not_found", retryable=True)
        # 准备 (usage, attempt, account, enterprise)，作为当前流程的中间状态或输出数据。
        usage, attempt, account, enterprise = row
        # 准备 dispatch_at，作为当前流程的中间状态或输出数据。
        dispatch_at = attempt.dispatch_started_at or usage.accounted_at
        # 准备 version_model，作为当前流程的中间状态或输出数据。
        version_model = None
        # 根据 attempt.cost_version_id_at_dispatch is not None 选择对应业务分支。
        if attempt.cost_version_id_at_dispatch is not None:
            # dispatch 冻结版本是计价依据；版本缺失不能回退到当前生效版本。
            version_model = await self._session.get(
                ProviderAccountCostVersion, int(attempt.cost_version_id_at_dispatch)
            )
            # 根据 version_model is None 选择对应业务分支。
            if version_model is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("frozen_cost_version_not_found", retryable=True)
        # 准备 version，作为当前流程的中间状态或输出数据。
        version = _version(version_model) if version_model is not None else None
        # 准备 fx，作为当前流程的中间状态或输出数据。
        fx = None
        # 准备 rate_lines，作为当前流程的中间状态或输出数据。
        rate_lines: tuple[DimensionRate, ...] = ()
        # 根据 version is not None and version.settlement_currency is not None 选择对应业务分支。
        if version is not None and version.settlement_currency is not None:
            # 仅有结算币种的版本需要 FX；FX 暂缺保留 None 供 consumer 标记 pending。
            try:
                # 调用 resolve_fx 获取 fx，供后续业务分支继续处理。
                fx = await self.resolve_fx(
                    enterprise_id=event.enterprise_id,
                    settlement_currency=version.settlement_currency,
                    base_currency=enterprise.base_currency,
                    at=_utc_time(dispatch_at),
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except CostingError as error:
                # 只有 FX 缺失允许转 pending，其他合同错误必须原样抛出。
                if error.code != "enterprise_fx_rate_missing":
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise
            # 根据 version.pricing_strategy is PricingStrategy.DIMENSION_RATES 选择对应业务分支。
            if version.pricing_strategy is PricingStrategy.DIMENSION_RATES:
                # 维度费率也按冻结 cost_version_id 读取，不能混入其他版本的 rate line。
                models = (
                    (
                        await self._session.execute(
                            select(ProviderAccountCostRateLine).where(
                                ProviderAccountCostRateLine.enterprise_id == event.enterprise_id,
                                ProviderAccountCostRateLine.cost_version_id == version.id,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                # 调用 tuple 获取 rate_lines，供后续业务分支继续处理。
                rate_lines = tuple(
                    DimensionRate(
                        usage_dimension=item.usage_dimension,
                        quantity_unit=item.quantity_unit,
                        unit_size=Decimal(item.unit_size),
                        settlement_unit_rate=Decimal(item.settlement_unit_rate),
                        provider_model_id=(int(item.provider_model_id) if item.provider_model_id else None),
                        service_tier=item.service_tier,
                    )
                    for item in models
                )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return UsageCostContext(
            enterprise_id=event.enterprise_id,
            base_currency=enterprise.base_currency,
            rounding_scale=int(enterprise.cost_rounding_scale),
            provider_account_id=int(account.id),
            account_scope=account.scope,
            provider_model_id=int(attempt.provider_model_id),
            service_tier=usage.normalized_service_tier,
            dispatch_started_at=_utc_time(dispatch_at),
            cost_version=version,
            fx=fx,
            rate_lines=rate_lines,
            reversal_target_usage_record_id=(int(usage.reversal_of_id) if usage.reversal_of_id is not None else None),
        )

    # 业务意图：解析结算币→本位币汇率快照。
    async def resolve_fx(
        self,
        *,
        enterprise_id: int,
        settlement_currency: str,
        base_currency: str,
        at: datetime,
    ) -> FxSnapshot:
        """
        解析结算币→本位币汇率快照。

        同币种直接返回 rate=1；否则取 at 时点已发布且生效的最新版本。
        """
        # 同币种不查汇率表，强制 rate=1 且无版本 ID
        if settlement_currency == base_currency:
            # 同币种没有外部汇率版本，固定快照能避免无意义的数据库查询。
            return FxSnapshot(
                settlement_currency,
                base_currency,
                Decimal("1"),
                None,
                "same_currency",
                at,
            )
        # 调用 scalar_one_or_none 获取 model，供后续业务分支继续处理。
        model = (
            await self._session.execute(
                select(EnterpriseFxRateVersion)
                .where(
                    EnterpriseFxRateVersion.enterprise_id == enterprise_id,
                    EnterpriseFxRateVersion.from_currency == settlement_currency,
                    EnterpriseFxRateVersion.to_currency == base_currency,
                    EnterpriseFxRateVersion.status == "published",
                    EnterpriseFxRateVersion.effective_from <= _db_time(at),
                    (
                        EnterpriseFxRateVersion.effective_to.is_(None)
                        | (EnterpriseFxRateVersion.effective_to > _db_time(at))
                    ),
                )
                .order_by(EnterpriseFxRateVersion.effective_from.desc())
            )
        ).scalar_one_or_none()
        # 跨币种只接受 at 时点已发布且有效的最新版本。
        if model is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("enterprise_fx_rate_missing", retryable=True)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return FxSnapshot(
            settlement_currency,
            base_currency,
            Decimal(model.rate),
            int(model.id),
            model.source_type,
            at,
        )

    # 业务意图：按企业+幂等键查询已有分录。
    async def get_entry_by_idempotency(self, enterprise_id: int, idempotency_key: str) -> PersistedCostEntry | None:
        """按企业+幂等键查询已有分录。"""
        # 调用 scalar_one_or_none 获取 model，供后续业务分支继续处理。
        model = (
            await self._session.execute(
                select(UsageCostEntry).where(
                    UsageCostEntry.enterprise_id == enterprise_id,
                    UsageCostEntry.idempotency_key == idempotency_key,
                )
            )
        ).scalar_one_or_none()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _entry_from_model(model) if model is not None else None

    # 业务意图：取用量关联的首条 payg/subscription 分录（供冲正）。
    async def get_cost_entry_for_usage(self, enterprise_id: int, usage_record_id: int) -> PersistedCostEntry | None:
        """取用量关联的首条 payg/subscription 分录（供冲正）。"""
        # 调用 first 获取 model，供后续业务分支继续处理。
        model = (
            (
                await self._session.execute(
                    select(UsageCostEntry)
                    .where(
                        UsageCostEntry.enterprise_id == enterprise_id,
                        UsageCostEntry.usage_record_id == usage_record_id,
                        UsageCostEntry.entry_type.in_(("payg_usage", "subscription_allocation")),
                    )
                    .order_by(UsageCostEntry.id)
                )
            )
            .scalars()
            .first()
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _entry_from_model(model) if model is not None else None

    # 业务意图：幂等追加不可变分录。
    async def append_entry(self, draft: CostEntryDraft) -> PersistedCostEntry:
        """
        幂等追加不可变分录。

        同键同 hash 直接返回；同键异 hash 冲突；flush 唯一约束冲突转业务错误。
        """
        # 调用 get_entry_by_idempotency 获取 existing，供后续业务分支继续处理。
        existing = await self.get_entry_by_idempotency(draft.enterprise_id, draft.idempotency_key)
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 同幂等键同 payload 复用原 entry，异 payload 作为不可变事实冲突拒绝。
            if existing.draft.payload_hash != draft.payload_hash:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("usage_cost_entry_payload_conflict")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return existing
        # 准备 entry_id，作为当前流程的中间状态或输出数据。
        entry_id = f"uce_{draft.payload_hash[:40]}"
        # 调用 UsageCostEntry 获取 model，供后续业务分支继续处理。
        model = UsageCostEntry(
            entry_id=entry_id,
            enterprise_id=draft.enterprise_id,
            idempotency_key=draft.idempotency_key,
            payload_hash=draft.payload_hash,
            usage_record_id=draft.usage_record_id,
            provider_account_id=draft.provider_account_id,
            cost_version_id=draft.cost_version_id,
            subscription_cycle_id=draft.subscription_cycle_id,
            subscription_cost_period_id=draft.subscription_cost_period_id,
            entry_type=draft.entry_type.value,
            direction=draft.direction.value,
            quota_eq_amount=draft.quota_eq_amount,
            settlement_amount=draft.settlement_amount,
            settlement_currency=draft.settlement_currency,
            fx_rate_version_id=draft.fx.rate_version_id,
            fx_rate_to_base=draft.fx.rate,
            base_amount=draft.base_amount,
            base_currency=draft.base_currency,
            calculation_snapshot=dict(draft.calculation_snapshot),
            source_statement_item_id=draft.source_statement_item_id,
            recognition_basis=draft.recognition_basis,
            reversal_of_id=draft.reversal_of_id,
            reason_code=draft.reason_code,
            approved_by_user_id=draft.approved_by_user_id,
            occurred_at=_db_time(draft.occurred_at),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        self._session.add(model)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self._session.flush()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except IntegrityError as exc:
            # 并发唯一键冲突统一转领域错误，让上层按幂等/补偿策略处理。
            raise CostingError("usage_cost_entry_integrity_conflict") from exc
        # PAYG is valued at its original fact time and already has the usage_valued event.
        if draft.entry_type is not EntryType.PAYG_USAGE:
            self._queue_posting_hour(model)
        return _entry_from_model(model)

    # 消费者与关账按相同顺序串行化，关账终态取自不可变分配所属单元。
    async def _subscription_allocation_closed(self, event: UsageValuedEvent, context: UsageCostContext) -> bool:
        """Serialize late consumers with closing and respect the frozen close watermark."""
        # 用冻结版本和派发时刻确定关账单元；先读取身份，再按 period → cycle 锁序读取最新状态。
        if context.cost_version is None or context.cost_version.cost_mode is not CostMode.SUBSCRIPTION:
            # 将 此分支约定的值 交还调用方，作为 _subscription_allocation_closed 的处理结果
            return False
        # 已落账分摊直接指向实际关账周期，优先于历史日期范围查询。
        allocation = (
            await self._session.execute(
                select(
                    UsageCostEntry.subscription_cycle_id,
                    UsageCostEntry.subscription_cost_period_id,
                )
                .where(
                    UsageCostEntry.enterprise_id == event.enterprise_id,
                    UsageCostEntry.usage_record_id == event.usage_record_id,
                    UsageCostEntry.provider_account_id == event.provider_account_id,
                    UsageCostEntry.subscription_cycle_id.is_not(None),
                )
                .order_by(UsageCostEntry.id)
                .limit(1)
            )
        ).first()
        # 保存 cycle_id 的阶段状态，供 _subscription_allocation_closed 后续判断与输出复用
        cycle_id = (
            allocation[0]
            if allocation is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else await self._session.scalar(
                select(SubscriptionBillingCycle.id).where(
                    SubscriptionBillingCycle.enterprise_id == event.enterprise_id,
                    SubscriptionBillingCycle.provider_account_id == event.provider_account_id,
                    SubscriptionBillingCycle.cost_version_id == context.cost_version.id,
                    SubscriptionBillingCycle.period_start <= _db_time(context.dispatch_started_at),
                    SubscriptionBillingCycle.period_end > _db_time(context.dispatch_started_at),
                )
            )
        )
        # 根据 cycle_id 识别可提前完成的路径，避免继续执行后续步骤
        if cycle_id is None:
            # 将 此分支约定的值 交还调用方，作为 _subscription_allocation_closed 的处理结果
            return False
        # 分期确认与直接周期关账采用相同的持锁顺序，避免消费与关账互相覆盖。
        period = await self._session.scalar(
            select(SubscriptionCostPeriod)
            .where(
                SubscriptionCostPeriod.subscription_cycle_id == cycle_id,
                SubscriptionCostPeriod.enterprise_id == event.enterprise_id,
                SubscriptionCostPeriod.period_start <= _db_time(context.dispatch_started_at),
                SubscriptionCostPeriod.period_end > _db_time(context.dispatch_started_at),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        # 异步调用完成后保留 cycle，供 _subscription_allocation_closed 后续步骤使用
        cycle = await self._session.scalar(
            select(SubscriptionBillingCycle)
            .where(
                SubscriptionBillingCycle.id == cycle_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        # 保存 target 的阶段状态，供 _subscription_allocation_closed 后续判断与输出复用
        target = period or cycle
        # 截止水位之后才落库的用量没有参与此次分摊，不能虚报为已完成。
        return bool(
            target is not None
            and target.status == "closed"
            and event.usage_record_id <= int(target.close_usage_cutoff_id or 0)
        )

    # 业务意图：写入/更新用量成本投影并触发按分录重算 recognized。
    async def set_usage_projection(
        self,
        event: UsageValuedEvent,
        *,
        context: UsageCostContext,
        costing_status: str,
        pending_subscription: bool = False,
        failure_code: str | None = None,
        failure_message: str | None = None,
        last_entry_id: int | None = None,
    ) -> UsageCostProjection:
        """写入/更新用量成本投影并触发按分录重算 recognized。"""
        # 调用 scalar_one_or_none 获取 projection，供后续业务分支继续处理。
        # 周期锁必须先于投影锁；关账后的首次消费也应从不可变分录恢复终态。
        if await self._subscription_allocation_closed(event, context):
            # 为 set_usage_projection 固定 (costing_status, pending_subscription) 的成员与顺序，后续处理以此集合为边界
            costing_status, pending_subscription = "valued", False
            # 保存 failure_code, failure_message 的阶段状态，供 set_usage_projection 后续判断与输出复用
            failure_code = failure_message = None
        # 按查询约定提取 projection，让后续逻辑区分空结果和实际记录
        projection = (
            await self._session.execute(
                select(UsageCostProjection)
                .where(
                    UsageCostProjection.enterprise_id == event.enterprise_id,
                    UsageCostProjection.usage_record_id == event.usage_record_id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 准备 cost_mode，作为当前流程的中间状态或输出数据。
        cost_mode = (
            context.cost_version.cost_mode.value
            if context.cost_version is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else ("zero_cost" if context.account_scope == "system" else "payg")
        )
        # 根据 projection is None 选择对应业务分支。
        if projection is None:
            # 首次消费建立用量投影；后续消费只更新状态和版本，不替换历史分录。
            projection = UsageCostProjection(
                enterprise_id=event.enterprise_id,
                usage_record_id=event.usage_record_id,
                provider_account_id=event.provider_account_id,
                cost_mode=cost_mode,
                base_currency=context.base_currency,
                recognized_base_cost=Decimal("0"),
                statement_confirmed_base_cost=Decimal("0"),
                pending_subscription_allocation=pending_subscription,
                reconciliation_status=("not_applicable" if costing_status == "not_applicable" else "pending"),
                costing_status=costing_status,
                failure_code=failure_code,
                failure_message=failure_message,
                last_cost_entry_id=last_entry_id,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self._session.add(projection)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # projection 是可重建缓存，失败信息可更新但 recognized 金额由分录重算。
            # 事件至少一次投递不能降级已关账或账单已确认的投影。
            if projection.costing_status == "valued" and costing_status in {"pending", "failed"}:
                # 为 set_usage_projection 固定 (costing_status, pending_subscription) 的成员与顺序，后续处理以此集合为边界
                costing_status, pending_subscription = "valued", False
                # 保存 failure_code, failure_message 的阶段状态，供 set_usage_projection 后续判断与输出复用
                failure_code = failure_message = None
            # 保存 projection.cost_mode 的阶段状态，供 set_usage_projection 后续判断与输出复用
            projection.cost_mode = cost_mode
            # 准备 projection.costing_status，作为当前流程的中间状态或输出数据。
            projection.costing_status = costing_status
            # 准备 projection.pending_subscription_allocation，作为当前流程的中间状态或输出数据。
            projection.pending_subscription_allocation = pending_subscription
            # 准备 projection.failure_code，作为当前流程的中间状态或输出数据。
            projection.failure_code = failure_code
            # 准备 projection.failure_message，作为当前流程的中间状态或输出数据。
            projection.failure_message = failure_message
            # 根据 last_entry_id is not None 选择对应业务分支。
            if last_entry_id is not None:
                # 准备 projection.last_cost_entry_id，作为当前流程的中间状态或输出数据。
                projection.last_cost_entry_id = last_entry_id
            # 准备 projection.version，作为当前流程的中间状态或输出数据。
            projection.version += 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 调用 rebuild_usage_projection 完成当前阶段的外部交互或状态处理。
        await self.rebuild_usage_projection(event.enterprise_id, event.usage_record_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return projection

    # 业务意图：锁住用量投影并登记一次账单确认，阻止不同批次重复调整同一计提。
    async def confirm_usage_statement(
        self,
        enterprise_id: int,
        usage_record_id: int,
        *,
        match_id: int,
        confirmed_base_amount: Decimal,
    ) -> None:
        """锁住用量投影并登记一次账单确认，阻止不同批次重复调整同一计提。"""
        # 调用 scalar_one_or_none 获取 projection，供后续业务分支继续处理。
        projection = (
            await self._session.execute(
                select(UsageCostProjection)
                .where(
                    UsageCostProjection.enterprise_id == enterprise_id,
                    UsageCostProjection.usage_record_id == usage_record_id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 根据 projection is None 选择对应业务分支。
        if projection is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_cost_projection_missing")
        # 根据 projection.last_reconciliation_match_id not in {None, match_id} 选择对应业务分支。
        if projection.last_reconciliation_match_id not in {None, match_id}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("reconciliation_usage_already_confirmed")
        # 准备 projection.statement_confirmed_base_cost，作为当前流程的中间状态或输出数据。
        projection.statement_confirmed_base_cost = confirmed_base_amount
        # 准备 projection.reconciliation_status，作为当前流程的中间状态或输出数据。
        projection.reconciliation_status = "confirmed"
        # 准备 projection.last_reconciliation_match_id，作为当前流程的中间状态或输出数据。
        projection.last_reconciliation_match_id = match_id
        # 准备 projection.version，作为当前流程的中间状态或输出数据。
        # statement_only 没有预估分录；官方确认就是首次完成成本计价。
        projection.costing_status = "valued"
        # 保存 projection.pending_subscription_allocation 的阶段状态，供 confirm_usage_statement 后续判断与输出复用
        projection.pending_subscription_allocation = False
        # 保存 projection.failure_code, projection.failure_message 的阶段状态，供 confirm_usage_statement 后续判断与输出复用
        projection.failure_code = projection.failure_message = None
        # 推进 projection.version 的累计状态，让后续判定包含本轮处理结果
        projection.version += 1

    # 业务意图：由用量相关分录重算 recognized_base_cost（debit-credit）。
    async def rebuild_usage_projection(self, enterprise_id: int, usage_record_id: int) -> UsageCostProjection | None:
        """由用量相关分录重算 recognized_base_cost（debit-credit）。"""
        # 调用 scalar_one_or_none 获取 projection，供后续业务分支继续处理。
        projection = (
            await self._session.execute(
                select(UsageCostProjection).where(
                    UsageCostProjection.enterprise_id == enterprise_id,
                    UsageCostProjection.usage_record_id == usage_record_id,
                )
            )
        ).scalar_one_or_none()
        # 根据 projection is None 选择对应业务分支。
        if projection is None:
            # 没有投影就没有可更新的缓存，调用方通常会在首次 set_usage_projection 前调用此方法。
            return None
        # 调用 all 获取 entries，供后续业务分支继续处理。
        entries = (
            (
                await self._session.execute(
                    select(UsageCostEntry)
                    .where(
                        UsageCostEntry.enterprise_id == enterprise_id,
                        UsageCostEntry.usage_record_id == usage_record_id,
                    )
                    # 状态已由锁定读取确认；金额也须当前读，不能沿用关账前的 RR 快照。
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
        # 调用 sum 获取 projection.recognized_base_cost，供后续业务分支继续处理。
        projection.recognized_base_cost = sum(
            (
                Decimal(item.base_amount) if item.direction == "debit" else -Decimal(item.base_amount)
                for item in entries
            ),
            Decimal("0"),
        )
        # debit 计提、credit 冲正，recognized 永远从不可变 entry 集合重算。
        if entries:
            # 调用 max 获取 projection.last_cost_entry_id，供后续业务分支继续处理。
            projection.last_cost_entry_id = max(int(item.id) for item in entries)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return projection

    # 业务意图：按 request 下全部用量投影汇总请求级成本状态。
    async def rebuild_request_projection(
        self, enterprise_id: int, request_id: str, *, at: datetime
    ) -> RequestCostProjection:
        """按 request 下全部用量投影汇总请求级成本状态。"""
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            (
                await self._session.execute(
                    select(UsageCostProjection)
                    .join(
                        UsageRecord,
                        (UsageRecord.enterprise_id == UsageCostProjection.enterprise_id)
                        & (UsageRecord.id == UsageCostProjection.usage_record_id),
                    )
                    .where(
                        UsageRecord.enterprise_id == enterprise_id,
                        UsageRecord.request_id == request_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        # 调用 get 获取 enterprise，供后续业务分支继续处理。
        enterprise = await self._session.get(Enterprise, enterprise_id)
        # request projection 的 base_currency 取企业当前配置，历史金额本身仍来自 entry 快照。
        if enterprise is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("enterprise_not_found")
        # 调用 scalar_one_or_none 获取 projection，供后续业务分支继续处理。
        projection = (
            await self._session.execute(
                select(RequestCostProjection)
                .where(
                    RequestCostProjection.enterprise_id == enterprise_id,
                    RequestCostProjection.request_id == request_id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 调用 sum 获取 recognized，供后续业务分支继续处理。
        recognized = sum((Decimal(row.recognized_base_cost) for row in rows), Decimal("0"))
        # 调用 sum 获取 confirmed，供后续业务分支继续处理。
        confirmed = sum((Decimal(row.statement_confirmed_base_cost) for row in rows), Decimal("0"))
        # 调用 sum 获取 pending，供后续业务分支继续处理。
        pending = sum(1 for row in rows if row.pending_subscription_allocation)
        # 准备 statuses，作为当前流程的中间状态或输出数据。
        statuses = {row.costing_status for row in rows}
        # 准备 reconciliation_statuses，作为当前流程的中间状态或输出数据。
        reconciliation_statuses = {getattr(row, "reconciliation_status", "pending") for row in rows}
        # 准备 applicable_statuses，作为当前流程的中间状态或输出数据。
        applicable_statuses = reconciliation_statuses - {"not_applicable"}
        # 准备 reconciliation_status，作为当前流程的中间状态或输出数据。
        reconciliation_status = (
            "not_applicable"
            if not applicable_statuses
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "disputed"
            if "disputed" in applicable_statuses
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "confirmed"
            if applicable_statuses == {"confirmed"}
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "pending"
            if "pending" in applicable_statuses
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "matched"
        )
        # 状态按 failed > pending > valued > not_applicable 优先级汇总整个 request。
        costing_status = (
            "failed"
            if "failed" in statuses
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "pending"
            if "pending" in statuses
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "valued"
            if statuses
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else "not_applicable"
        )
        # 调用 dict 获取 values，供后续业务分支继续处理。
        values = dict(
            base_currency=enterprise.base_currency,
            recognized_base_cost=recognized,
            statement_confirmed_base_cost=confirmed,
            pending_subscription_allocation_count=pending,
            costing_status=costing_status,
            reconciliation_status=reconciliation_status,
            last_reconciliation_match_id=max(
                (
                    int(value)
                    for row in rows
                    if (value := getattr(row, "last_reconciliation_match_id", None)) is not None
                ),
                default=None,
            ),
            last_cost_entry_id=max(
                (int(row.last_cost_entry_id) for row in rows if row.last_cost_entry_id),
                default=None,
            ),
            rebuilt_at=_db_time(at),
        )
        # 根据 projection is None 选择对应业务分支。
        if projection is None:
            # 请求级投影不存在时创建；已有投影只更新派生字段并递增版本。
            projection = RequestCostProjection(enterprise_id=enterprise_id, request_id=request_id, **values)
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self._session.add(projection)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 遍历 values.items()，逐项执行当前集合的处理逻辑。
            for key, value in values.items():
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(projection, key, value)
            # 准备 projection.version，作为当前流程的中间状态或输出数据。
            projection.version += 1
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return projection

    # 业务意图：企业已确认成本净值（全部台账 debit-credit）。
    async def recognized_total(self, enterprise_id: int) -> Decimal:
        """企业已确认成本净值（全部台账 debit-credit）。"""
        # 企业总额直接聚合不可变分录，credit 冲正从 debit 总额中扣除。
        debit = func.coalesce(
            func.sum(case((UsageCostEntry.direction == "debit", UsageCostEntry.base_amount), else_=0)),
            0,
        )
        # 调用 coalesce 获取 credit，供后续业务分支继续处理。
        credit = func.coalesce(
            func.sum(case((UsageCostEntry.direction == "credit", UsageCostEntry.base_amount), else_=0)),
            0,
        )
        # 调用 scalar_one 获取 value，供后续业务分支继续处理。
        value = (
            await self._session.execute(select(debit - credit).where(UsageCostEntry.enterprise_id == enterprise_id))
        ).scalar_one()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decimal(value)

    # 业务意图：准备关账单元：冻结用量水位、统计合格用量与未决 attempt。
    async def prepare_close(self, unit_ref: CloseUnitRef, *, at: datetime) -> SubscriptionCloseUnit:
        """准备关账单元：冻结用量水位、统计合格用量与未决 attempt。"""
        # 根据 not isinstance(unit_ref, CloseUnitRef) 选择对应业务分支。
        if not isinstance(unit_ref, CloseUnitRef):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("unit_ref must be CloseUnitRef")
        # 准备 period，作为当前流程的中间状态或输出数据。
        period = None
        # 根据 unit_ref.kind == 'cost_period' 选择对应业务分支。
        if unit_ref.kind == "cost_period":
            # cost_period 先反查父 billing cycle；两者都锁定后再读取关账水位。
            period = (
                await self._session.execute(
                    select(SubscriptionCostPeriod)
                    .where(SubscriptionCostPeriod.id == unit_ref.unit_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            # 根据 period is None 选择对应业务分支。
            if period is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise CostingError("subscription_close_unit_not_found")
            # 调用 int 获取 cycle_id，供后续业务分支继续处理。
            cycle_id = int(period.subscription_cycle_id)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # billing_cycle 引用直接使用 unit_id，目标周期仍会在下一查询中加锁。
            cycle_id = unit_ref.unit_id
        # 调用 scalar_one_or_none 获取 cycle，供后续业务分支继续处理。
        cycle = (
            await self._session.execute(
                select(SubscriptionBillingCycle).where(SubscriptionBillingCycle.id == cycle_id).with_for_update()
            )
        ).scalar_one_or_none()
        # 根据 cycle is None 选择对应业务分支。
        if cycle is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_close_unit_not_found")
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = period or cycle
        # 根据 target.status not in {'ready', 'closing', 'failed', 'closed'} 选择对应业务分支。
        if target.status not in {"ready", "closing", "failed", "closed"}:
            # 只有 ready/恢复态单元允许进入关账，open 单元仍可接收晚到用量。
            raise CostingError("subscription_cycle_not_ready")
        # 首次关账冻结 usage 高水位与未决 attempt 计数，后续批次只推进游标
        if target.close_usage_cutoff_id is None and target.status != "closed":
            # cutoff 固定后，后续关账批次不会把新到用量混入当前期间。
            cutoff = (
                await self._session.execute(
                    select(func.max(UsageRecord.id))
                    .join(
                        ProviderAttempt,
                        (ProviderAttempt.enterprise_id == UsageRecord.enterprise_id)
                        & (ProviderAttempt.id == UsageRecord.provider_attempt_id),
                    )
                    .where(
                        UsageRecord.enterprise_id == cycle.enterprise_id,
                        UsageRecord.provider_account_id == cycle.provider_account_id,
                        ProviderAttempt.dispatch_started_at >= target.period_start,
                        ProviderAttempt.dispatch_started_at < target.period_end,
                    )
                )
            ).scalar_one()
            # 调用 int 获取 target.close_usage_cutoff_id，供后续业务分支继续处理。
            target.close_usage_cutoff_id = int(cutoff or 0)
            # 调用 scalar_one 获取 target.unresolved_attempt_count_at_close，供后续业务分支继续处理。
            target.unresolved_attempt_count_at_close = (
                await self._session.execute(
                    select(func.count())
                    .select_from(ProviderAttempt)
                    .where(
                        ProviderAttempt.enterprise_id == cycle.enterprise_id,
                        ProviderAttempt.account_id == cycle.provider_account_id,
                        ProviderAttempt.dispatch_started_at >= target.period_start,
                        ProviderAttempt.dispatch_started_at < target.period_end,
                        ProviderAttempt.may_have_consumed.is_(True),
                        ProviderAttempt.status.in_(("dispatching", "unknown_usage")),
                    )
                )
            ).scalar_one()
            # 准备 target.status，作为当前流程的中间状态或输出数据。
            target.status = "closing"
            # 准备 target.version，作为当前流程的中间状态或输出数据。
            target.version += 1
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self._session.flush()
        # cutoff 之后按同一周期条件统计可分摊用量和游标，返回不可变的关账快照。
        eligible = self._eligible_subscription_statement(cycle, period=period).subquery()
        # 调用 one 获取 (eligible_count, total, last_usage_id)，供后续业务分支继续处理。
        eligible_count, total, last_usage_id = (
            await self._session.execute(
                select(
                    func.count(eligible.c.id),
                    func.coalesce(func.sum(eligible.c.quota_eq_amount), 0),
                    func.max(eligible.c.id),
                )
            )
        ).one()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SubscriptionCloseUnit(
            unit_id=unit_ref.unit_id,
            enterprise_id=int(cycle.enterprise_id),
            provider_account_id=int(cycle.provider_account_id),
            cost_version_id=int(cycle.cost_version_id),
            subscription_cycle_id=int(cycle.id),
            subscription_cost_period_id=(int(period.id) if period is not None else None),
            recognition_base_amount=Decimal(
                period.recognition_base_amount if period is not None else cycle.base_fee_amount
            ),
            recognition_settlement_amount=Decimal(
                period.recognition_settlement_amount if period is not None else cycle.original_fee_amount
            ),
            settlement_currency=(period.settlement_currency if period is not None else cycle.original_fee_currency),
            fx=FxSnapshot(
                period.settlement_currency if period is not None else cycle.original_fee_currency,
                cycle.base_currency,
                Decimal(period.fx_rate_to_base if period is not None else cycle.fx_rate_to_base),
                int(fx_version_id)
                if (fx_version_id := period.fx_rate_version_id if period is not None else cycle.fx_rate_version_id)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None,
                "subscription_cost_period" if period is not None else "subscription_cycle",
                _utc_time(target.period_start),
                "billing_confirmation_time",
            ),
            rounding_scale=int(cycle.rounding_scale),
            status=target.status,
            close_usage_cutoff_id=int(target.close_usage_cutoff_id or 0),
            close_cursor_usage_record_id=(
                int(target.close_cursor_usage_record_id) if target.close_cursor_usage_record_id is not None else None
            ),
            total_usage_quota_eq=Decimal(total),
            eligible_usage_count=int(eligible_count),
            last_usage_record_id=int(last_usage_id) if last_usage_id is not None else None,
            allocated_base_cost=Decimal(target.allocated_base_cost),
            unresolved_attempt_count=int(target.unresolved_attempt_count_at_close),
            unit_ref=unit_ref,
        )

    # 业务意图：构建合格订阅用量查询（周期内、截止水位、排除已冲正）。
    @staticmethod
    def _eligible_subscription_statement(
        cycle: SubscriptionBillingCycle,
        *,
        period: SubscriptionCostPeriod | None = None,
    ):
        """构建合格订阅用量查询（周期内、截止水位、排除已冲正）。"""
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = period or cycle
        # 调用 where 获取 reversed_ids，供后续业务分支继续处理。
        reversed_ids = select(UsageRecord.reversal_of_id).where(
            UsageRecord.enterprise_id == cycle.enterprise_id,
            UsageRecord.accounting_kind == "reversal",
            UsageRecord.reversal_of_id.is_not(None),
            UsageRecord.id <= int(target.close_usage_cutoff_id or 0),
        )
        # 反向 usage 只作为排除集合，不让已冲正原事实再次参与订阅分摊。
        return (
            select(UsageRecord)
            .join(
                ProviderAttempt,
                (ProviderAttempt.enterprise_id == UsageRecord.enterprise_id)
                & (ProviderAttempt.id == UsageRecord.provider_attempt_id),
            )
            .where(
                UsageRecord.enterprise_id == cycle.enterprise_id,
                UsageRecord.provider_account_id == cycle.provider_account_id,
                UsageRecord.id <= int(target.close_usage_cutoff_id or 0),
                UsageRecord.accounting_kind.in_(("usage", "replacement")),
                UsageRecord.id.not_in(reversed_ids),
                ProviderAttempt.dispatch_started_at >= target.period_start,
                ProviderAttempt.dispatch_started_at < target.period_end,
            )
            .order_by(UsageRecord.id)
        )

    # 业务意图：分页加载合格订阅用量为 SubscriptionUsage。
    async def _eligible_subscription_usages(
        self,
        cycle: SubscriptionBillingCycle,
        period: SubscriptionCostPeriod | None = None,
        *,
        after: int | None,
        limit: int | None,
    ) -> tuple[SubscriptionUsage, ...]:
        """分页加载合格订阅用量为 SubscriptionUsage。"""
        # 调用 _eligible_subscription_statement 获取 statement，供后续业务分支继续处理。
        statement = self._eligible_subscription_statement(cycle, period=period)
        # 根据 after is not None 选择对应业务分支。
        if after is not None:
            # cursor 使用 usage_record_id 严格递增，保证批次重放不会重复读取。
            statement = statement.where(UsageRecord.id > after)
        # 根据 limit is not None 选择对应业务分支。
        if limit is not None:
            # limit 控制关账批次大小，避免一次加载整个周期的用量。
            statement = statement.limit(limit)
        # 调用 all 获取 models，供后续业务分支继续处理。
        models = (await self._session.execute(statement)).scalars().all()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(
            SubscriptionUsage(
                int(model.id),
                Decimal(model.quota_eq_amount),
                _utc_time(model.accounted_at),
                model.accounting_kind,
            )
            for model in models
        )

    # 业务意图：加载关账下一批用量。
    async def load_close_batch(
        self,
        unit: SubscriptionCloseUnit,
        *,
        after_usage_record_id: int | None,
        limit: int,
    ) -> tuple[SubscriptionUsage, ...]:
        """加载关账下一批用量。"""
        # 调用 get 获取 cycle，供后续业务分支继续处理。
        cycle = await self._session.get(SubscriptionBillingCycle, unit.subscription_cycle_id)
        # 关账批次只依赖 unit 中冻结的 cycle/period 身份，缺失时返回稳定业务错误。
        if cycle is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_close_unit_not_found")
        # 准备 period，作为当前流程的中间状态或输出数据。
        period = (
            await self._session.get(SubscriptionCostPeriod, unit.subscription_cost_period_id)
            if unit.subscription_cost_period_id is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._eligible_subscription_usages(
            cycle,
            period,
            after=after_usage_record_id,
            limit=limit,
        )

    # 业务意图：关账写出分录（复用幂等 append_entry）。
    async def append_close_entry(self, entry: CostEntryDraft) -> None:
        """关账写出分录（复用幂等 append_entry）。"""
        # 调用 append_entry 完成当前阶段的外部交互或状态处理。
        await self.append_entry(entry)

    # 业务意图：关账成功后清除对应请求的待分摊状态，成本仍从不可变分录重建。
    async def finalize_subscription_projections(
        self,
        cycle: SubscriptionBillingCycle,
        period: SubscriptionCostPeriod | None,
    ) -> None:
        """关账成功后清除对应请求的待分摊状态，成本仍从不可变分录重建。"""
        # 调用 all 获取 usages，供后续业务分支继续处理。
        usages = (
            (await self._session.execute(self._eligible_subscription_statement(cycle, period=period))).scalars().all()
        )
        # 调用 set 获取 request_ids，供后续业务分支继续处理。
        request_ids: set[str] = set()
        # 遍历 usages，逐项执行当前集合的处理逻辑。
        for usage in usages:
            # 调用 rebuild_usage_projection 获取 projection，供后续业务分支继续处理。
            projection = await self.rebuild_usage_projection(cycle.enterprise_id, usage.id)
            # 根据 projection is not None 选择对应业务分支。
            if projection is not None:
                # 准备 projection.pending_subscription_allocation，作为当前流程的中间状态或输出数据。
                projection.pending_subscription_allocation = False
                # 准备 projection.costing_status，作为当前流程的中间状态或输出数据。
                projection.costing_status = "valued"
                # 准备 projection.version，作为当前流程的中间状态或输出数据。
                projection.version += 1
                # 调用 add 完成当前阶段的外部交互或状态处理。
                request_ids.add(usage.request_id)
        # 遍历 sorted(request_ids)，逐项执行当前集合的处理逻辑。
        for request_id in sorted(request_ids):
            # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
            await self.rebuild_request_projection(
                cycle.enterprise_id, request_id, at=_utc_time((period or cycle).period_end)
            )

    # 业务意图：推进关账游标与控制合计；子期间全部 closed 时回写 cycle。
    async def advance_close(
        self,
        unit_ref: CloseUnitRef,
        *,
        cursor: int | None,
        allocated_base_cost: Decimal,
        status: str,
        at: datetime,
    ) -> None:
        """推进关账游标与控制合计；子期间全部 closed 时回写 cycle。"""
        # 根据 not isinstance(unit_ref, CloseUnitRef) 选择对应业务分支。
        if not isinstance(unit_ref, CloseUnitRef):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise TypeError("unit_ref must be CloseUnitRef")
        # 准备 period，作为当前流程的中间状态或输出数据。
        period = (
            await self._session.get(SubscriptionCostPeriod, unit_ref.unit_id)
            if unit_ref.kind == "cost_period"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )
        # 准备 cycle_id，作为当前流程的中间状态或输出数据。
        cycle_id = period.subscription_cycle_id if period is not None else unit_ref.unit_id
        # 调用 get 获取 cycle，供后续业务分支继续处理。
        cycle = await self._session.get(SubscriptionBillingCycle, cycle_id)
        # 同一 unit 的 cursor、控制合计和状态在一个 session 中推进。
        if cycle is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_close_unit_not_found")
        # 准备 target，作为当前流程的中间状态或输出数据。
        target = period or cycle
        # 准备 target.close_cursor_usage_record_id，作为当前流程的中间状态或输出数据。
        target.close_cursor_usage_record_id = cursor
        # 调用 set 获取 control_types，供后续业务分支继续处理。
        control_types = set(
            (
                await self._session.execute(
                    select(UsageCostEntry.entry_type).where(
                        UsageCostEntry.enterprise_id == cycle.enterprise_id,
                        UsageCostEntry.subscription_cycle_id == cycle.id,
                        (
                            UsageCostEntry.subscription_cost_period_id == period.id
                            if period is not None
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else UsageCostEntry.subscription_cost_period_id.is_(None)
                        ),
                    )
                )
            ).scalars()
        )
        # 根据 'subscription_idle' in control_types 选择对应业务分支。
        if "subscription_idle" in control_types:
            # 已存在 idle 控制分录时，以固定费全额作为 idle，禁止重复加 allocated。
            target.allocated_base_cost = Decimal("0")
            # 调用 Decimal 获取 target.idle_base_cost，供后续业务分支继续处理。
            target.idle_base_cost = Decimal(
                period.recognition_base_amount if period is not None else cycle.base_fee_amount
            )
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 target.allocated_base_cost，作为当前流程的中间状态或输出数据。
            target.allocated_base_cost = allocated_base_cost
            # 准备 target.idle_base_cost，作为当前流程的中间状态或输出数据。
            target.idle_base_cost = (
                Decimal(period.recognition_base_amount if period is not None else cycle.base_fee_amount)
                - allocated_base_cost
            )
        # 调用 Decimal 获取 target.total_usage_quota_eq，供后续业务分支继续处理。
        target.total_usage_quota_eq = Decimal(
            (
                await self._session.execute(
                    select(func.coalesce(func.sum(UsageCostEntry.quota_eq_amount), 0)).where(
                        UsageCostEntry.enterprise_id == cycle.enterprise_id,
                        UsageCostEntry.subscription_cycle_id == cycle.id,
                        (
                            UsageCostEntry.subscription_cost_period_id == period.id
                            if period is not None
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else UsageCostEntry.subscription_cost_period_id.is_(None)
                        ),
                        UsageCostEntry.entry_type == "subscription_allocation",
                    )
                )
            ).scalar_one()
            or Decimal("0")
        )
        # 准备 target.status，作为当前流程的中间状态或输出数据。
        target.status = status
        # 准备 target.closed_at，作为当前流程的中间状态或输出数据。
        target.closed_at = _db_time(at) if status == "closed" else None
        # 准备 target.version，作为当前流程的中间状态或输出数据。
        target.version += 1
        # 根据 period is not None and status == 'closed' 选择对应业务分支。
        if period is not None and status == "closed":
            # cost period 全部关闭后才汇总回父 cycle，并校验 allocated + idle 控制合计。
            await self._session.flush()
            # 调用 all 获取 children，供后续业务分支继续处理。
            children = (
                (
                    await self._session.execute(
                        select(SubscriptionCostPeriod).where(SubscriptionCostPeriod.subscription_cycle_id == cycle.id)
                    )
                )
                .scalars()
                .all()
            )
            # 根据 children and all((child.status == 'closed' for child in children)) 选择对应业务分支。
            if children and all(child.status == "closed" for child in children):
                # 子期间全部完成后父周期才可关闭，父级金额从子期间汇总而非单独重算。
                cycle.allocated_base_cost = sum(
                    (Decimal(child.allocated_base_cost) for child in children), Decimal("0")
                )
                # 调用 sum 获取 cycle.idle_base_cost，供后续业务分支继续处理。
                cycle.idle_base_cost = sum((Decimal(child.idle_base_cost) for child in children), Decimal("0"))
                # 调用 sum 获取 cycle.total_usage_quota_eq，供后续业务分支继续处理。
                cycle.total_usage_quota_eq = sum(
                    (Decimal(child.total_usage_quota_eq) for child in children), Decimal("0")
                )
                # 根据 cycle.allocated_base_cost + cycle.idle_base_cost != Decimal(cycle.base_fee_amount) 选择对应业务分支。
                if cycle.allocated_base_cost + cycle.idle_base_cost != Decimal(cycle.base_fee_amount):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise CostingError("subscription_period_control_total_mismatch")
                # 准备 cycle.status，作为当前流程的中间状态或输出数据。
                cycle.status = "closed"
                # 调用 _db_time 获取 cycle.closed_at，供后续业务分支继续处理。
                cycle.closed_at = _db_time(at)
                # 准备 cycle.version，作为当前流程的中间状态或输出数据。
                cycle.version += 1
        # 根据 status == 'closed' 选择对应业务分支。
        if status == "closed":
            # 调用 finalize_subscription_projections 完成当前阶段的外部交互或状态处理。
            await self.finalize_subscription_projections(cycle, period)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()


# 业务意图：成本写路径工作单元：单事务 + repository。
class SqlAlchemyCostingUnitOfWork:
    """成本写路径工作单元：单事务 + repository。"""

    # 业务意图：保存 session 工厂。
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """保存 session 工厂。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session: AsyncSession | None = None
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository: SqlAlchemyCostingRepository
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = False

    # 业务意图：开启 session/事务并构造仓储。
    async def __aenter__(self) -> SqlAlchemyCostingUnitOfWork:
        """开启 session/事务并构造仓储。"""
        # 调用 _session_factory 获取 self._session，供后续业务分支继续处理。
        self._session = self._session_factory()
        # 调用 begin 完成当前阶段的外部交互或状态处理。
        await self._session.begin()
        # 调用 SqlAlchemyCostingRepository 获取 self.repository，供后续业务分支继续处理。
        self.repository = SqlAlchemyCostingRepository(self._session)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：未 commit 则回滚并关闭 session。
    async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
        """未 commit 则回滚并关闭 session。"""
        # 根据 self._session is None 选择对应业务分支。
        if self._session is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 根据 not self._completed 选择对应业务分支。
        if not self._completed:
            # 未显式 commit 的退出一律回滚，避免异常路径把半成品事实留在会话中。
            await self._session.rollback()
        # 调用 close 完成当前阶段的外部交互或状态处理。
        await self._session.close()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：提交事务。
    async def commit(self) -> None:
        """提交事务。"""
        # 根据 self._session is None 选择对应业务分支。
        if self._session is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("costing unit of work is not active")
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await self._session.commit()
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = True

    # 业务意图：回滚事务。
    async def rollback(self) -> None:
        """回滚事务。"""
        # 根据 self._session is None 选择对应业务分支。
        if self._session is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("costing unit of work is not active")
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await self._session.rollback()
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = True


# 业务意图：创建 SqlAlchemyCostingUnitOfWork 的工厂。
class SqlAlchemyCostingUnitOfWorkFactory:
    """创建 SqlAlchemyCostingUnitOfWork 的工厂。"""

    # 业务意图：保存 async_sessionmaker。
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """保存 async_sessionmaker。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory

    # 业务意图：构造新的工作单元实例。
    def __call__(self) -> SqlAlchemyCostingUnitOfWork:
        """构造新的工作单元实例。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SqlAlchemyCostingUnitOfWork(self._session_factory)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "PersistedCostEntry",
    "SqlAlchemyCostingRepository",
    "SqlAlchemyCostingUnitOfWork",
    "SqlAlchemyCostingUnitOfWorkFactory",
    "UsageCostContext",
]
