"""
Application service for immutable QUOTA-EQ usage facts and corrections.

不可变 QUOTA-EQ 用量事实与纠正的应用服务。

事实只追加不改写；纠正通过冲正+替换两条新事实表达。
"""

# 模块说明：实现 application 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 application 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 application 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 application 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 application 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingFactRepository,
    AccountingKind,
    AccountingUnitOfWorkFactory,
    EvidenceMode,
    FactConflictError,
    ImmutableFactError,
    NormalizedQuantitySnapshot,
    OutboxRecord,
    UsageCorrection,
    UsageFact,
    UsageFactContext,
    UsageNormalizationResult,
    UsageQuality,
    canonical_digest,
    positive_int,
    safe_code,
    safe_snapshot,
    utc_datetime,
)

# 复用共享边界 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import (
    FrozenAttemptPricing,
    frozen_usage_snapshot,
)


# 业务意图：记录一次不可变用量事实的命令对象（入账路径）.


# 业务意图：Record provider-native PAYG usage with an attempt-frozen pricing rule.
@dataclass(frozen=True)
class RecordGovernanceUsageCommand:
    """Record provider-native PAYG usage with an attempt-frozen pricing rule."""

    # 准备 context，作为当前流程的中间状态或输出数据。
    context: UsageFactContext
    # 准备 normalization，作为当前流程的中间状态或输出数据。
    normalization: UsageNormalizationResult
    # 准备 pricing，作为当前流程的中间状态或输出数据。
    pricing: FrozenAttemptPricing
    # 准备 usage_quality，作为当前流程的中间状态或输出数据。
    usage_quality: UsageQuality
    # 准备 evidence_mode，作为当前流程的中间状态或输出数据。
    evidence_mode: EvidenceMode
    # 准备 evidence_snapshot，作为当前流程的中间状态或输出数据。
    evidence_snapshot: dict[str, Any]
    # 准备 accounted_at，作为当前流程的中间状态或输出数据。
    accounted_at: datetime
    # 保存 billing_service_tier 的阶段状态，供 application 后续判断与输出复用
    billing_service_tier: str | None = None
    # 保存 outbound_quantities 的阶段状态，供 application 后续判断与输出复用
    outbound_quantities: NormalizedQuantitySnapshot | None = None

    # 业务意图：Validate the selected route and freeze accounting evidence.
    def __post_init__(self) -> None:
        """Validate the selected route and freeze accounting evidence."""
        # 真实用量必须匹配派发时冻结的供应商、账号、模型和 billing profile。
        if self.context.provider_id != self.pricing.provider_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage provider does not match frozen attempt pricing")
        # 根据 self.context.provider_account_id != self.pricing.provider_account_id 选择对应业务分支。
        if self.context.provider_account_id != self.pricing.provider_account_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage account does not match frozen attempt pricing")
        # 根据 self.context.model_identity.valuation_model.id != self.pricing.collection_id 选择对应业务分支。
        if self.context.model_identity.valuation_model.id != self.pricing.collection_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage model does not match frozen attempt pricing")
        # 事实的质量和证据枚举仍由命令对象在边界处校验。
        if not isinstance(self.usage_quality, UsageQuality):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage_quality is invalid")
        # 根据 not isinstance(self.evidence_mode, EvidenceMode) 选择对应业务分支。
        if not isinstance(self.evidence_mode, EvidenceMode):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("evidence_mode is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "evidence_snapshot",
            dict(safe_snapshot(self.evidence_snapshot, field_name="evidence_snapshot")),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "accounted_at", utc_datetime(self.accounted_at, "accounted_at"))


# 业务意图：替换既有用量事实的命令：生成冲正 + 新事实。
@dataclass(frozen=True)
class ReplaceUsageCommand:
    """替换既有用量事实的命令：生成冲正 + 新事实。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 target_fact_id，作为当前流程的中间状态或输出数据。
    target_fact_id: int
    # 准备 normalization，作为当前流程的中间状态或输出数据。
    normalization: UsageNormalizationResult
    # 准备 usage_quality，作为当前流程的中间状态或输出数据。
    usage_quality: UsageQuality
    # 准备 evidence_mode，作为当前流程的中间状态或输出数据。
    evidence_mode: EvidenceMode
    # 准备 evidence_snapshot，作为当前流程的中间状态或输出数据。
    evidence_snapshot: dict[str, Any]
    # 准备 reason_code，作为当前流程的中间状态或输出数据。
    reason_code: str
    # 准备 corrected_at，作为当前流程的中间状态或输出数据。
    corrected_at: datetime

    # 业务意图：校验企业/目标 fact id、原因码与证据快照。
    def __post_init__(self) -> None:
        """校验企业/目标 fact id、原因码与证据快照。"""
        # 纠正目标必须是正整数，reason_code 与证据快照都要经过安全规范化。
        positive_int(self.enterprise_id, "enterprise_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.target_fact_id, "target_fact_id")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.reason_code, "reason_code")
        # 根据 not isinstance(self.usage_quality, UsageQuality) 选择对应业务分支。
        if not isinstance(self.usage_quality, UsageQuality):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage_quality is invalid")
        # 纠正不能改变事实的证据模式类型。
        if not isinstance(self.evidence_mode, EvidenceMode):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("evidence_mode is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "evidence_snapshot",
            dict(safe_snapshot(self.evidence_snapshot, field_name="evidence_snapshot")),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "corrected_at", utc_datetime(self.corrected_at, "corrected_at"))


# 业务意图：record_usage 结果：事实、outbox 与是否幂等重放。
@dataclass(frozen=True)
class RecordUsageResult:
    """record_usage 结果：事实、outbox 与是否幂等重放。"""

    # 准备 fact，作为当前流程的中间状态或输出数据。
    fact: UsageFact
    # 准备 outbox，作为当前流程的中间状态或输出数据。
    outbox: OutboxRecord
    # 准备 replayed，作为当前流程的中间状态或输出数据。
    replayed: bool


# 业务意图：用量纠正结果：纠正聚合、双 outbox 事件与是否重放。
@dataclass(frozen=True)
class CorrectionResult:
    """用量纠正结果：纠正聚合、双 outbox 事件与是否重放。"""

    # 准备 correction，作为当前流程的中间状态或输出数据。
    correction: UsageCorrection
    # 准备 outbox，作为当前流程的中间状态或输出数据。
    outbox: tuple[OutboxRecord, OutboxRecord]
    # 准备 replayed，作为当前流程的中间状态或输出数据。
    replayed: bool


# 业务意图：基于 kind 与部件列表生成稳定 fact_key。
def _stable_key(kind: AccountingKind, *parts: object) -> str:
    """基于 kind 与部件列表生成稳定 fact_key。"""
    # 调用 canonical_digest 获取 digest，供后续业务分支继续处理。
    digest = canonical_digest({"kind": kind.value, "parts": [str(part) for part in parts]})
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"{kind.value}:{digest}"


# 业务意图：对用量事实完整载荷做 canonical digest，用于冲突检测。
def _payload_hash(
    *,
    context: UsageFactContext,
    kind: AccountingKind,
    fact_key: str,
    normalization: UsageNormalizationResult,
    governance_pricing_snapshot: dict[str, Any] | None,
    quota_eq_amount: Decimal,
    usage_quality: UsageQuality,
    evidence_mode: EvidenceMode,
    evidence_snapshot: dict[str, Any],
    accounted_at: datetime,
    reversal_of_id: int | None = None,
    replacement_of_id: int | None = None,
    correction_group_key: str | None = None,
) -> str:
    """对用量事实完整载荷做 canonical digest，用于冲突检测。"""
    # hash 覆盖上下文、归一化结果、计费快照和纠正关系，确保只读追加幂等。
    return canonical_digest(
        {
            "context": context.to_json(),
            "accounting_kind": kind.value,
            "fact_key": fact_key,
            "normalization": normalization.to_json(),
            "governance_pricing_snapshot": governance_pricing_snapshot,
            "quota_eq_amount": quota_eq_amount,
            "usage_quality": usage_quality.value,
            "evidence_mode": evidence_mode.value,
            "evidence_snapshot": evidence_snapshot,
            "accounted_at": accounted_at,
            "reversal_of_id": reversal_of_id,
            "replacement_of_id": replacement_of_id,
            "correction_group_key": correction_group_key,
        }
    )


# 业务意图：由 UsageFact 构建 outbox 投递记录.
def build_usage_outbox(fact: UsageFact) -> OutboxRecord:
    """
    由 UsageFact 构建 outbox 投递记录.

    Args:
        fact: 已构建或已持久化的用量事实。

    Returns:
        OutboxRecord。
    """
    # outbox aggregate_id 需要持久化后的 fact id，未 flush 的事实不能投递。
    if fact.id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("persisted usage fact id is required for outbox")
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "usage_record_id": fact.id,
        "enterprise_id": fact.context.enterprise_id,
        "request_id": fact.context.request_id,
        "provider_attempt_id": fact.context.provider_attempt_id,
        "provider_account_id": fact.context.provider_account_id,
        "cost_version_id_at_dispatch": fact.context.cost_version_id_at_dispatch,
        "accounting_kind": fact.accounting_kind.value,
        "quota_eq_amount": fact.quota_eq_amount,
        "normalized_quantity_snapshot": fact.normalized_quantities.to_json(),
        "governance_pricing_snapshot": (
            dict(fact.governance_pricing_snapshot) if fact.governance_pricing_snapshot is not None else None
        ),
        "accounted_at": fact.accounted_at,
        "correction_group_key": fact.correction_group_key,
    }
    # Only the immutable request context may supply a trace, never the current retry worker.
    trace = fact.context.routing_snapshot.get("trace_id")
    payload["trace_id"] = trace if isinstance(trace, str) else ""
    payload_version = 2
    # payload 同时保留金额、数量和计费快照，消费者无需回查可重建事实语义。
    payload_hash = canonical_digest(payload)
    # event_id 由事实 id、记账类型和 payload 版本决定，天然支持幂等重放。
    event_id = canonical_digest(
        {
            "usage_record_id": fact.id,
            "accounting_kind": fact.accounting_kind.value,
            "payload_version": payload_version,
        }
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return OutboxRecord(
        event_id=event_id,
        enterprise_id=fact.context.enterprise_id,
        aggregate_id=str(fact.id),
        event_type="usage_valued",
        payload_version=payload_version,
        payload_hash=payload_hash,
        payload=payload,
        occurred_at=fact.accounted_at,
        correction_group_key=fact.correction_group_key,
    )


async def ensure_usage_outbox(repository: AccountingFactRepository, fact: UsageFact, *, replayed: bool) -> OutboxRecord:
    """A replay must reuse the receipt that was committed with the fact."""
    event = build_usage_outbox(fact)
    if replayed and fact.id is not None:
        receipt = await repository.get_usage_outbox(fact.context.enterprise_id, fact.id)
        if receipt is not None:
            if receipt.payload_hash != canonical_digest(receipt.payload):
                raise FactConflictError("outbox_payload_conflict")
            if receipt.event_id == event.event_id and receipt.payload_hash != event.payload_hash:
                raise FactConflictError("outbox_payload_conflict")
            return receipt
    return await repository.append_outbox(event)


# 业务意图：由 RecordUsageCommand 计算 QUOTA-EQ 并构建不可变 UsageFact.


# 业务意图：Value an actual provider attempt using only its dispatch-frozen rule.
def build_governance_usage_fact(
    command: RecordGovernanceUsageCommand,
) -> UsageFact:
    """Value an actual provider attempt using only its dispatch-frozen rule."""
    # 治理计费使用 attempt 冻结的规则对真实用量估值，实际账单不反向改价。
    valuation = command.pricing.value_actual(
        command.normalization.normalized_quantities,
        evidence={
            "raw_usage": command.normalization.raw_usage.to_json(),
            **command.evidence_snapshot,
        },
        occurred_at=command.accounted_at,
        billing_service_tier=command.billing_service_tier,
        outbound_quantities=command.outbound_quantities,
    )
    # 将估值结果重新封装为冻结 snapshot，保证 UsageFact 可独立审计。
    frozen = frozen_usage_snapshot(command.pricing, valuation)
    # 调用 _stable_key 获取 fact_key，供后续业务分支继续处理。
    fact_key = _stable_key(
        AccountingKind.USAGE,
        command.context.provider_attempt_id,
        command.normalization.raw_usage.evidence_version,
    )
    # 调用 _payload_hash 获取 digest，供后续业务分支继续处理。
    digest = _payload_hash(
        context=command.context,
        kind=AccountingKind.USAGE,
        fact_key=fact_key,
        normalization=command.normalization,
        governance_pricing_snapshot=frozen,
        quota_eq_amount=valuation.quota_eq_amount,
        usage_quality=command.usage_quality,
        evidence_mode=command.evidence_mode,
        evidence_snapshot=command.evidence_snapshot,
        accounted_at=command.accounted_at,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UsageFact(
        context=command.context,
        accounting_kind=AccountingKind.USAGE,
        fact_key=fact_key,
        fact_payload_hash=digest,
        raw_usage=command.normalization.raw_usage,
        normalized_quantities=command.normalization.normalized_quantities,
        usage_normalization_version=command.normalization.usage_normalization_version,
        governance_pricing_snapshot=frozen,
        quota_eq_amount=valuation.quota_eq_amount,
        usage_quality=command.usage_quality,
        evidence_mode=command.evidence_mode,
        evidence_snapshot=command.evidence_snapshot,
        accounted_at=command.accounted_at,
    )


# 业务意图：Persist one fact per billable attempt and append-only corrections.
class UsageAccountingService:
    """
    Persist one fact per billable attempt and append-only corrections.

    用量会计应用服务：不可变事实入账与纠正编排。
    """

    # 业务意图：注入 AccountingUnitOfWorkFactory。
    def __init__(self, unit_of_work_factory: AccountingUnitOfWorkFactory) -> None:
        """注入 AccountingUnitOfWorkFactory。"""
        # 准备 self._uow_factory，作为当前流程的中间状态或输出数据。
        self._uow_factory = unit_of_work_factory

    # 业务意图：幂等写入 USAGE 事实与 outbox.
    async def record_usage(self, command: RecordGovernanceUsageCommand) -> RecordUsageResult:
        """
        幂等写入 USAGE 事实与 outbox.

        同 fact_key 已存在且 hash 一致则标记 replayed；hash 冲突抛 FactConflictError。

        Args:
            command: RecordGovernanceUsageCommand。

        Returns:
            RecordUsageResult。
        """
        # 仅从准入冻结的治理计费契约生成事实，保持事实与幂等摘要可重现。
        fact = build_governance_usage_fact(command)
        # 事务边界：事实与 outbox 同事务提交，保证至少一次投递可恢复
        async with self._uow_factory() as uow:
            # 先用 enterprise + fact_key 做幂等查询，避免并发重试重复记账。
            existing = await uow.repository.get_fact_by_key(
                fact.context.enterprise_id,
                fact.fact_key,
            )
            # 事实内容完全一致时复用已持久化的投递回执。
            if existing is not None:
                # 同 key 不同 payload 说明调用方的事实内容发生冲突。
                if existing.fact_payload_hash != fact.fact_payload_hash:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise FactConflictError("usage_fact_payload_conflict")
                event = await ensure_usage_outbox(uow.repository, existing, replayed=True)
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await uow.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return RecordUsageResult(existing, event, True)
            # 首次写入先追加不可变事实，再追加对应 outbox，最后一次性提交。
            persisted = await uow.repository.append_fact(fact)
            # 调用 append_outbox 获取 event，供后续业务分支继续处理。
            event = await uow.repository.append_outbox(build_usage_outbox(persisted))
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await uow.commit()
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return RecordUsageResult(persisted, event, False)

    # 业务意图：对目标 USAGE 事实做冲正并写入替换事实.
    async def replace_usage(self, command: ReplaceUsageCommand) -> CorrectionResult:
        """
        对目标 USAGE 事实做冲正并写入替换事实.

        步骤：加载目标 → 拒绝重复纠正 → 写 REVERSAL 事实 → 写 REPLACEMENT 事实 →
        双 outbox。全程在同一 UoW 事务中。

        Args:
            command: ReplaceUsageCommand。

        Returns:
            CorrectionResult。

        Raises:
            ImmutableFactError: 目标不存在、类型不符或已纠正。
            FactConflictError: 载荷冲突。
        """
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._uow_factory() as uow:
            # 纠正全程复用同一 UoW，确保冲正、替换和两个 outbox 原子落库。
            result = await self.append_correction(uow.repository, command)
            await uow.commit()
            return result

    @staticmethod
    async def append_correction(repository: AccountingFactRepository, command: ReplaceUsageCommand) -> CorrectionResult:
        """Append both facts, supply corrections and outboxes in the caller's transaction."""
        target = await repository.get_fact(command.enterprise_id, command.target_fact_id)
        # 目标不存在时不能推断其上下文或生成纠正事实。
        if target is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ImmutableFactError("usage_fact_not_found")
        # reversal 本身不能再次被替换，避免形成无穷纠正链。
        if target.accounting_kind is AccountingKind.REVERSAL:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ImmutableFactError("reversal_fact_cannot_be_replaced")
        # 归一化版本必须保持一致，否则旧事实与新证据不可比较。
        if command.normalization.usage_normalization_version != target.usage_normalization_version:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ImmutableFactError("replacement_normalization_version_changed")
        # 一个目标事实只能有一组冲正/替换，重复请求按不可变约束拒绝。
        if await repository.correction_exists(command.enterprise_id, command.target_fact_id):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ImmutableFactError("usage_fact_already_corrected")
        # 调用 canonical_digest 获取 group_key，供后续业务分支继续处理。
        group_key = canonical_digest(
            {
                "target_fact_id": target.id,
                "evidence_version": command.normalization.raw_usage.evidence_version,
                "reason_code": command.reason_code,
            }
        )
        # 调用 UsageNormalizationResult 获取 reversal_normalization，供后续业务分支继续处理。
        reversal_normalization = UsageNormalizationResult(
            raw_usage=target.raw_usage,
            normalized_quantities=target.normalized_quantities,
            usage_normalization_version=target.usage_normalization_version,
        )
        # 调用 _stable_key 获取 reversal_key，供后续业务分支继续处理。
        reversal_key = _stable_key(
            AccountingKind.REVERSAL,
            target.id,
            command.normalization.raw_usage.evidence_version,
        )
        # 调用 _payload_hash 获取 reversal_hash，供后续业务分支继续处理。
        reversal_hash = _payload_hash(
            context=target.context,
            kind=AccountingKind.REVERSAL,
            fact_key=reversal_key,
            normalization=reversal_normalization,
            governance_pricing_snapshot=(
                dict(target.governance_pricing_snapshot) if target.governance_pricing_snapshot is not None else None
            ),
            quota_eq_amount=target.quota_eq_amount,
            usage_quality=target.usage_quality,
            evidence_mode=target.evidence_mode,
            evidence_snapshot=dict(target.evidence_snapshot),
            accounted_at=command.corrected_at,
            reversal_of_id=target.id,
            correction_group_key=group_key,
        )
        # 调用 UsageFact 获取 reversal，供后续业务分支继续处理。
        reversal = UsageFact(
            context=target.context,
            accounting_kind=AccountingKind.REVERSAL,
            fact_key=reversal_key,
            fact_payload_hash=reversal_hash,
            raw_usage=target.raw_usage,
            normalized_quantities=target.normalized_quantities,
            usage_normalization_version=target.usage_normalization_version,
            governance_pricing_snapshot=target.governance_pricing_snapshot,
            quota_eq_amount=target.quota_eq_amount,
            usage_quality=target.usage_quality,
            evidence_mode=target.evidence_mode,
            evidence_snapshot=dict(target.evidence_snapshot),
            accounted_at=command.corrected_at,
            reversal_of_id=target.id,
            correction_group_key=group_key,
        )
        # 准备 replacement_governance_snapshot，作为当前流程的中间状态或输出数据。
        replacement_governance_snapshot = None
        # 修正只替换归一化用量；仍从原事实恢复准入价格，禁止读取当前发布规则。
        frozen = dict(target.governance_pricing_snapshot or {})
        # 恢复完整尝试契约；缺少原始证据时拒绝修正而不是补用当前价格。
        pricing = FrozenAttemptPricing.from_snapshot(dict(frozen["attempt_pricing"]))
        # 使用新用量和修正证据重算，日历时点仍由冻结契约固定在原准入时刻。
        replacement_valuation = pricing.value_actual(
            command.normalization.normalized_quantities,
            evidence={
                "raw_usage": command.normalization.raw_usage.to_json(),
                **command.evidence_snapshot,
            },
            occurred_at=command.corrected_at,
            billing_service_tier=frozen.get("actual_valuation", {}).get("service_tier"),
        )
        # 准备 replacement_amount，作为当前流程的中间状态或输出数据。
        replacement_amount = replacement_valuation.quota_eq_amount
        # 替代事实携带新的估值结果及原准入来源，便于追溯差异而不覆盖原账。
        replacement_governance_snapshot = frozen_usage_snapshot(
            pricing,
            replacement_valuation,
        )
        # replacement 使用新归一化数量，但继承目标事实的上下文和计费来源。
        replacement_key = _stable_key(
            AccountingKind.REPLACEMENT,
            target.id,
            command.normalization.raw_usage.evidence_version,
        )
        # 调用 _payload_hash 获取 replacement_hash，供后续业务分支继续处理。
        replacement_hash = _payload_hash(
            context=target.context,
            kind=AccountingKind.REPLACEMENT,
            fact_key=replacement_key,
            normalization=command.normalization,
            governance_pricing_snapshot=replacement_governance_snapshot,
            quota_eq_amount=replacement_amount,
            usage_quality=command.usage_quality,
            evidence_mode=command.evidence_mode,
            evidence_snapshot=command.evidence_snapshot,
            accounted_at=command.corrected_at,
            replacement_of_id=target.id,
            correction_group_key=group_key,
        )
        # 调用 UsageFact 获取 replacement，供后续业务分支继续处理。
        replacement = UsageFact(
            context=target.context,
            accounting_kind=AccountingKind.REPLACEMENT,
            fact_key=replacement_key,
            fact_payload_hash=replacement_hash,
            raw_usage=command.normalization.raw_usage,
            normalized_quantities=command.normalization.normalized_quantities,
            usage_normalization_version=command.normalization.usage_normalization_version,
            governance_pricing_snapshot=replacement_governance_snapshot,
            quota_eq_amount=replacement_amount,
            usage_quality=command.usage_quality,
            evidence_mode=command.evidence_mode,
            evidence_snapshot=command.evidence_snapshot,
            accounted_at=command.corrected_at,
            replacement_of_id=target.id,
            correction_group_key=group_key,
        )
        # 先持久化两条纠正事实，再分别构建 outbox，保证纠正组完整可见。
        persisted_reversal = await repository.append_fact(reversal)
        # 调用 append_fact 获取 persisted_replacement，供后续业务分支继续处理。
        persisted_replacement = await repository.append_fact(replacement)
        # 调用 append_outbox 获取 reversal_event，供后续业务分支继续处理。
        if target.usage_quality is UsageQuality.ESTIMATED and command.usage_quality is UsageQuality.EXACT:
            await repository.apply_estimate_correction(target, persisted_reversal, persisted_replacement)
        reversal_event = await repository.append_outbox(build_usage_outbox(persisted_reversal))
        # 调用 append_outbox 获取 replacement_event，供后续业务分支继续处理。
        replacement_event = await repository.append_outbox(build_usage_outbox(persisted_replacement))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CorrectionResult(
            correction=UsageCorrection(persisted_reversal, persisted_replacement),
            outbox=(reversal_event, replacement_event),
            replayed=False,
        )

    # 业务意图：只读重算 fact 的 QUOTA-EQ 金额，不落库.
    @staticmethod
    def recalculate_fact(fact: UsageFact) -> Decimal:
        """
        只读重算 fact 的 QUOTA-EQ 金额，不落库.

        用于对账校验持久化金额是否与冻结费率一致。

        Args:
            fact: 已有 UsageFact。

        Returns:
            重算后的 Decimal 金额。
        """
        # 对账重算只恢复原事实的准入冻结契约，不读取当前目录、日历或折算版本。
        frozen = dict(fact.governance_pricing_snapshot or {})
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            FrozenAttemptPricing.from_snapshot(dict(frozen["attempt_pricing"]))
            .value_actual(
                fact.normalized_quantities,
                evidence=dict(fact.evidence_snapshot),
                occurred_at=fact.accounted_at,
                billing_service_tier=frozen.get("actual_valuation", {}).get("service_tier"),
            )
            .quota_eq_amount
        )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "CorrectionResult",
    "RecordGovernanceUsageCommand",
    "RecordUsageResult",
    "ReplaceUsageCommand",
    "UsageAccountingService",
    "build_governance_usage_fact",
    "build_usage_outbox",
]
