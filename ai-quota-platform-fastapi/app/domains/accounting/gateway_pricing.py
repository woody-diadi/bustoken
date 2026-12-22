"""Provider-native pricing frozen after a gateway route is selected."""

# 模块说明：实现 gateway_pricing 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 gateway_pricing 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass, field, replace 依赖，使 gateway_pricing 使用标准接口完成其职责
from dataclasses import dataclass, field, replace

# 装配 datetime 依赖，使 gateway_pricing 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 gateway_pricing 使用标准接口完成其职责
from decimal import Decimal

# 装配 MappingProxyType 依赖，使 gateway_pricing 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any 依赖，使 gateway_pricing 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    NormalizedQuantitySnapshot,
    canonical_digest,
    safe_snapshot,
)

# 复用共享边界 app.domains.accounting.pricing_contracts，避免在本模块复制其规则
from app.domains.accounting.pricing_contracts import (
    BillableUsageSnapshot,
    GovernancePricingError,
    GovernancePricingMode,
    GovernancePricingRuleSnapshot,
    GovernanceValuationSnapshot,
)

# 复用共享边界 app.domains.accounting.pricing_materials，避免在本模块复制其规则
from app.domains.accounting.pricing_materials import RequestPricingMaterials

# 复用共享边界 app.domains.accounting.pricing_resolver，避免在本模块复制其规则
from app.domains.accounting.pricing_resolver import (
    GovernancePricingRuleResolver,
    PricingRuleResolutionContext,
    SqlAlchemyPricingRuleSource,
)


# 业务意图：从归一化结果中提取 provider 可计费维度。
def billable_usage_from_normalized(
    quantities: NormalizedQuantitySnapshot,
    *,
    evidence: Mapping[str, Any],
) -> BillableUsageSnapshot:
    """
    从归一化结果中提取 provider 可计费维度。

    input/output 的互斥维度和附加量会进入实际结算；原始快照中的协议聚合值
    不在这里重新解释，避免分析字段被重复当成可计费数量。

    Args:
        quantities: 已完成协议语义归一化的数量快照。
        evidence: 与实际 usage 对应的 provider 证据。

    Returns:
        只包含计费维度及其证据的 BillableUsageSnapshot。
    """
    # 准备 billable，作为当前流程的中间状态或输出数据。
    billable = {
        "input_tokens": Decimal(quantities.input_tokens),
        "output_tokens": Decimal(quantities.output_tokens),
        "cache_read_tokens": Decimal(quantities.cache_read_tokens),
        "cache_creation_tokens": Decimal(quantities.cache_creation_tokens),
        "reasoning_tokens": Decimal(quantities.reasoning_tokens),
        **dict(quantities.additional_quantities),
    }
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return BillableUsageSnapshot(quantities=billable, evidence=evidence)


# 业务意图：Route identity, full published rule, and pre-dispatch estimate for one attempt.
@dataclass(frozen=True)
class FrozenAttemptPricing:
    """Route identity, full published rule, and pre-dispatch estimate for one attempt."""

    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int
    # 准备 collection_id，作为当前流程的中间状态或输出数据。
    collection_id: int
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str
    # 准备 rule，作为当前流程的中间状态或输出数据。
    rule: GovernancePricingRuleSnapshot
    # 准备 estimate，作为当前流程的中间状态或输出数据。
    estimate: GovernanceValuationSnapshot
    # 调用 field 获取 governance_policy，供后续业务分支继续处理。
    governance_policy: Mapping[str, Any] = field(default_factory=dict)
    # 经 field 取得 downgrade_quotes，供 gateway_pricing 后续步骤使用
    downgrade_quotes: Mapping[str, FrozenAttemptPricing] = field(default_factory=dict)

    # 业务意图：Reject a pricing snapshot that does not belong to the selected route.
    def __post_init__(self) -> None:
        """Reject a pricing snapshot that does not belong to the selected route."""
        # 为 __post_init__ 固定 ranks 的成员与顺序，后续处理以此集合为边界
        ranks = {"flex": 0, "default": 1, "priority": 2, "ultrafast": 3}
        # 经 dict 取得 quotes，供 __post_init__ 后续步骤使用
        quotes = dict(self.downgrade_quotes)
        # 逐轮处理 quotes.items，使 __post_init__ 按声明的范围推进
        for tier, quote in quotes.items():
            # A lower quote belongs to the same tenant, publication and admission instant;
            # independent profile/unit/calendar choices cannot justify mixing pricing versions.
            if (
                tier != quote.service_tier
                or quote.route_key[:4] != self.route_key[:4]
                or ranks.get(tier, 99) >= ranks.get(self.service_tier, -1)
                or quote.downgrade_quotes
                or (
                    quote.rule.enterprise_id,
                    quote.rule.id,
                    quote.rule.version_no,
                    quote.rule.checksum,
                    quote.rule.pricing_mode,
                    quote.estimate.occurred_at,
                )
                != (
                    self.rule.enterprise_id,
                    self.rule.id,
                    self.rule.version_no,
                    self.rule.checksum,
                    self.rule.pricing_mode,
                    self.estimate.occurred_at,
                )
                or any(
                    quote.rule.catalog_snapshot.get(key) != self.rule.catalog_snapshot.get(key)
                    for key in ("id", "version_no", "checksum")
                )
            ):
                # 终止 __post_init__ 此条失败路径，将异常交给调用方决定后续处理
                raise GovernancePricingError("frozen_pricing_downgrade_quote_invalid")
        # 调用 object.__setattr__ 完成 __post_init__ 此阶段的边界操作
        object.__setattr__(self, "downgrade_quotes", MappingProxyType(quotes))
        # 规则必须先与已选 provider 对齐，防止跨路由复用冻结快照。
        if self.rule.provider_id != self.provider_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("pricing rule provider does not match selected route")
        # 有 account scope 的规则只能用于该账户；无 scope 规则允许继承 provider 级配置。
        if self.rule.provider_account_id is not None and self.rule.provider_account_id != self.provider_account_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("pricing_rule_account_scope_mismatch")
        # 快照来自数据库或 JSON 时先做安全拷贝，避免外部 Mapping 被后续修改。
        policy = dict(safe_snapshot(self.governance_policy, field_name="governance_policy"))
        # 新构造的快照按规则模式生成完整策略；持久化恢复必须提供策略证据。
        if not policy:
            # 准备 policy，作为当前流程的中间状态或输出数据。
            policy = {
                "mode": self.rule.pricing_mode.value,
                "reason": None,
                "approved_by_user_id": None,
                "approved_at": None,
            }
            # 调用 canonical_digest 获取 policy['policy_checksum']，供后续业务分支继续处理。
            policy["policy_checksum"] = canonical_digest(policy)
        # 请求携带的治理模式必须与实际解析出的规则一致。
        if policy.get("mode") != self.rule.pricing_mode.value:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("gateway_governance_mode_mismatch")
        # checksum 覆盖业务字段，校验通过后再恢复到 policy 供持久化使用。
        checksum = policy.pop("policy_checksum", None)
        # 根据 checksum != canonical_digest(policy) 选择对应业务分支。
        if checksum != canonical_digest(policy):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("gateway_governance_policy_integrity_failed")
        # 准备 policy['policy_checksum']，作为当前流程的中间状态或输出数据。
        policy["policy_checksum"] = checksum
        # EXEMPT 规则必须绑定账户，并保留完整的人工审批证据。
        if self.rule.pricing_mode is GovernancePricingMode.EXEMPT:
            # 根据 self.rule.provider_account_id != self.provider_account_id 选择对应业务分支。
            if self.rule.provider_account_id != self.provider_account_id:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernancePricingError("gateway_exempt_rule_account_required")
            # 根据 any((not policy.get(name) for name in ('reason', 'approved_by_user_id', 'approved… 选择对应业务分支。
            if any(not policy.get(name) for name in ("reason", "approved_by_user_id", "approved_at")):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GovernancePricingError("gateway_exemption_approval_required")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "governance_policy", policy)
        # 估算结果必须来自同一条冻结规则，避免 reserve 与 settle 使用不同价格。
        if self.estimate.rule.id != self.rule.id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("pricing estimate rule does not match frozen rule")
        # PAYG 还需要核对模型、服务层级，并确认 billing profile 唯一。
        if self.rule.pricing_mode is GovernancePricingMode.PAYG:
            # 根据 self.estimate.collection_id != self.collection_id 选择对应业务分支。
            if self.estimate.collection_id != self.collection_id:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("pricing estimate model does not match selected route")
            # 根据 self.estimate.service_tier != self.service_tier 选择对应业务分支。
            if self.estimate.service_tier != self.service_tier:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("pricing estimate tier does not match selected route")

    @property
    def quota_eq_amount(self) -> Decimal:
        """Return the amount that must be atomically reserved before dispatch."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.estimate.quota_eq_amount

    # 业务意图：Stable route identity used to prove sticky replay does not change pricing.
    @property
    def route_key(self) -> tuple[int, int, int, int, str]:
        """Stable route identity used to prove sticky replay does not change pricing."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            self.provider_id,
            self.provider_account_id,
            self.provider_model_id,
            self.collection_id,
            self.service_tier,
        )

    def for_service_tier(self, tier: str | None) -> FrozenAttemptPricing:
        """Only admission-frozen downgrade quotes may replace outbound pricing."""
        # 根据 tier、self.service_tier 识别可提前完成的路径，避免继续执行后续步骤
        if tier is None or tier == self.service_tier:
            # 将 self 交还调用方，作为 for_service_tier 的处理结果
            return self
        # 经 self.downgrade_quotes.get 取得 quote，供 for_service_tier 后续步骤使用
        quote = self.downgrade_quotes.get(tier)
        # 依据 quote 区分处理路径，保证 for_service_tier 只执行适用分支
        if quote is None:
            # Approved exemptions have no monetary downgrade; PAYG cannot silently ignore missing evidence.
            if self.rule.pricing_mode is GovernancePricingMode.EXEMPT:
                # 将 self 交还调用方，作为 for_service_tier 的处理结果
                return self
            # 终止 for_service_tier 此条失败路径，将异常交给调用方决定后续处理
            raise GovernancePricingError("frozen_pricing_downgrade_quote_invalid")
        # 将 quote 交还调用方，作为 for_service_tier 的处理结果
        return quote

    # 业务意图：Settle actual provider usage with the exact rule frozen at dispatch.
    def value_actual(
        self,
        quantities: NormalizedQuantitySnapshot,
        *,
        evidence: Mapping[str, Any],
        occurred_at: datetime,
        billing_service_tier: str | None = None,
        outbound_quantities: NormalizedQuantitySnapshot | None = None,
    ) -> GovernanceValuationSnapshot:
        """Settle actual provider usage with the exact rule frozen at dispatch."""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        selected = self.for_service_tier(billing_service_tier)
        # 依据 selected、self 区分处理路径，保证 value_actual 只执行适用分支
        if selected is not self:
            # 经 selected.value_actual 取得 downgraded，供 value_actual 后续步骤使用
            downgraded = selected.value_actual(quantities, evidence=evidence, occurred_at=occurred_at)
            # 经 self.value_actual 取得 outbound，供 value_actual 后续步骤使用
            outbound = self.value_actual(outbound_quantities or quantities, evidence=evidence, occurred_at=occurred_at)
            # 依据 downgraded.quota_eq_amount、outbound.quota_eq_amount 区分处理路径，保证 value_actual 只执行适用分支
            if downgraded.quota_eq_amount > outbound.quota_eq_amount:
                # 核对 downgraded.billable_usage 满足 value_actual 的预期契约
                assert downgraded.billable_usage is not None
                # 将 replace、downgraded、outbound.quota_eq_amount、outbound.… 交还调用方，作为 value_actual 的处理结果
                return replace(
                    downgraded,
                    quota_eq_amount=outbound.quota_eq_amount,
                    unrounded_quota_eq_amount=outbound.unrounded_quota_eq_amount,
                    billable_usage=BillableUsageSnapshot(
                        quantities=downgraded.billable_usage.quantities,
                        evidence={
                            **dict(downgraded.billable_usage.evidence),
                            "tier_downgrade_cost_capped": True,
                            "uncapped_quota_eq_amount": str(downgraded.quota_eq_amount),
                            "outbound_quota_eq_amount": str(outbound.quota_eq_amount),
                        },
                    ),
                )
            # 将 downgraded 交还调用方，作为 value_actual 的处理结果
            return downgraded
        # 删除 occurred_at
        del occurred_at
        # 豁免路线保持准入时的零扣额；其他路线使用冻结的普通用量价格。
        if self.rule.pricing_mode is GovernancePricingMode.EXEMPT:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.rule.calculate_exempt()
        # 其余模式为 PAYG，只将 provider 可计费维度交给费率规则。
        return self.rule.calculate_payg(
            billable_usage_from_normalized(quantities, evidence=evidence),
            collection_id=self.collection_id,
            service_tier=self.service_tier,
            occurred_at=self.estimate.occurred_at,
        )

    # 业务意图：Serialize all inputs required for historical settlement and correction.
    def to_json(self) -> dict[str, Any]:
        """Expand the domain quote for calculations and comparisons; persist with to_snapshot()."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "route": {
                "provider_id": self.provider_id,
                "provider_account_id": self.provider_account_id,
                "provider_model_id": self.provider_model_id,
                "collection_id": self.collection_id,
                "service_tier": self.service_tier,
            },
            "pricing_rule": self.rule.to_json(),
            "estimate": self.estimate.to_json(),
            "governance_policy": dict(self.governance_policy),
            "downgrade_quotes": {tier: quote.to_json() for tier, quote in self.downgrade_quotes.items()},
        }

    def to_snapshot(self) -> dict[str, Any]:
        """Persist the complete quote using the sole compact storage format."""

        # Keep expanded JSON as a domain representation, never as a database writer format.
        from app.domains.accounting.pricing_snapshot import pack_pricing_snapshot

        # 将 pack_pricing_snapshot、self.to_json 交还调用方，作为 to_snapshot 的处理结果
        return pack_pricing_snapshot(self.to_json())

    @classmethod
    def from_snapshot(cls, value: Mapping[str, Any]) -> FrozenAttemptPricing:
        """Restore local materials and run the full existing monetary integrity checks."""

        # A malformed or old persisted envelope cannot fall back to current configuration.
        from app.domains.accounting.pricing_snapshot import expand_pricing_snapshot

        # 将 cls.from_json、expand_pricing_snapshot、value 交还调用方，作为 from_snapshot 的处理结果
        return cls.from_json(expand_pricing_snapshot(value))

    # 业务意图：Restore a dispatched rule and recompute its estimate for integrity checking.
    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> FrozenAttemptPricing:
        """Restore a dispatched rule and recompute its estimate for integrity checking."""
        # 先恢复 route/rule，再按模式重建 estimate，而不是盲信持久化金额。
        route = dict(value["route"])
        # 调用 from_json 获取 rule，供后续业务分支继续处理。
        rule = GovernancePricingRuleSnapshot.from_json(dict(value["pricing_rule"]))
        # 调用 dict 获取 estimate_json，供后续业务分支继续处理。
        estimate_json = dict(value["estimate"])
        # PAYG 需要完整 billable usage、证据和发生时间才能复算。
        if rule.pricing_mode is GovernancePricingMode.PAYG:
            # 调用 dict 获取 usage_json，供后续业务分支继续处理。
            usage_json = dict(estimate_json["billable_usage"])
            # 准备 occurred_at，作为当前流程的中间状态或输出数据。
            occurred_at = (
                datetime.fromisoformat(str(estimate_json["occurred_at"]))
                if estimate_json.get("occurred_at") is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            )
            # 调用 calculate_payg 获取 estimate，供后续业务分支继续处理。
            estimate = rule.calculate_payg(
                BillableUsageSnapshot(
                    quantities={name: Decimal(str(amount)) for name, amount in dict(usage_json["quantities"]).items()},
                    evidence=dict(usage_json.get("evidence") or {}),
                ),
                collection_id=int(route["collection_id"]),
                service_tier=str(route["service_tier"]),
                occurred_at=occurred_at,
            )
        # 仅剩豁免模式可跳过用量复算，其金额仍须通过下面的快照完整性检查。
        else:
            # 调用 calculate_exempt 获取 estimate，供后续业务分支继续处理。
            estimate = rule.calculate_exempt()
        # 复算结果必须与持久化 estimate 完全一致，保证快照没有被篡改。
        if estimate.to_json() != estimate_json:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("frozen_pricing_estimate_integrity_failed")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            provider_id=int(route["provider_id"]),
            provider_account_id=int(route["provider_account_id"]),
            provider_model_id=int(route["provider_model_id"]),
            collection_id=int(route["collection_id"]),
            service_tier=str(route["service_tier"]),
            rule=rule,
            estimate=estimate,
            # 恢复必须携带治理策略证据；缺失字段直接报错，不能按现配置补齐。
            governance_policy=dict(value["governance_policy"]),
            downgrade_quotes={
                tier: cls.from_json(quote) for tier, quote in dict(value.get("downgrade_quotes") or {}).items()
            },
        )


# 业务意图：Resolve and freeze one route-bound governance rule after selection.
class GatewayAttemptPricingService:
    """Resolve and freeze one route-bound governance rule after selection."""

    # 业务意图：Bind the pricing source to the attempt-creation transaction.
    def __init__(self, session: AsyncSession, *, materials: RequestPricingMaterials | None = None) -> None:
        """Bind the pricing source to the attempt-creation transaction."""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session
        # 调用 GovernancePricingRuleResolver 获取 self._resolver，供后续业务分支继续处理。
        self._source = SqlAlchemyPricingRuleSource(session)
        # 经 GovernancePricingRuleResolver 取得 self._resolver，供 __init__ 后续步骤使用
        self._resolver = GovernancePricingRuleResolver(self._source)

        # 复用共享边界 app.domains.accounting.model_prices，避免在本模块复制其规则
        from app.domains.accounting.model_prices import ModelPriceService

        # 保存 self._materials 的阶段状态，供 __init__ 后续判断与输出复用
        self._materials = materials
        # 经 ModelPriceService 取得 self._prices，供 __init__ 后续步骤使用
        self._prices = ModelPriceService(session, materials=materials)

    async def preload(self, contexts: list[PricingRuleResolutionContext]) -> None:
        """Batch rule headers while the admission publication gate is held."""
        # 依据 self._materials 区分处理路径，保证 preload 只执行适用分支
        if self._materials is not None:
            # 逐轮处理 contexts，使 preload 按声明的范围推进
            for context in contexts:
                # 调用 self._materials.check 完成 preload 此阶段的边界操作
                self._materials.check(self._session, context.enterprise_id, context.at)
        # 等待 self._source.prefetch 完成 preload 此阶段的边界操作
        await self._source.prefetch(contexts)

    # 业务意图：Resolve the selected account's unique rule and calculate its reservation.
    async def prepare(
        self,
        *,
        enterprise_id: int,
        provider_id: int,
        provider_account_id: int,
        provider_model_id: int,
        collection_id: int,
        service_tier: str,
        estimated_quantities: NormalizedQuantitySnapshot,
        governance_mode: str,
        governance_exemption_reason: str | None,
        governance_exemption_approved_by_user_id: int | None,
        governance_exemption_approved_at: datetime | None,
        at: datetime,
    ) -> FrozenAttemptPricing:
        """Resolve the selected account's unique rule and calculate its reservation."""
        # 依据 self._materials 区分处理路径，保证 prepare 只执行适用分支
        if self._materials is not None:
            # 调用 self._materials.check 完成 prepare 此阶段的边界操作
            self._materials.check(self._session, enterprise_id, at)
        # Resolve one account override plus its supplier calendar at admission.
        rule = await self._resolver.resolve(
            PricingRuleResolutionContext(
                enterprise_id=enterprise_id,
                provider_id=provider_id,
                provider_account_id=provider_account_id,
                at=at,
            )
        )
        # 外部声明的治理模式必须与解析结果一致，不能由请求方覆盖规则。
        if rule.pricing_mode.value != governance_mode:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("gateway_governance_mode_mismatch")
        # 保存 unbound_rule 的阶段状态，供 prepare 后续判断与输出复用
        unbound_rule = rule
        # 为 prepare 固定 downgrade_quotes 的成员与顺序，后续处理以此集合为边界
        downgrade_quotes = {}
        # PAYG 预估采用上界证据，为 reserve 阶段保留足够额度并冻结 profile 集合。
        if rule.pricing_mode is GovernancePricingMode.PAYG:
            # Bind the sole enterprise original-price source before computing any reservation.
            # 绑定企业原价与中央折算版本后才计算预估，供应商规则只提供倍率和日历。
            rule = await self._prices.bind(rule, collection_id, service_tier, at)
            # 调用 calculate_payg 获取 estimate，供后续业务分支继续处理。
            estimate = rule.calculate_payg(
                billable_usage_from_normalized(
                    estimated_quantities,
                    evidence={
                        "quality": "upper_bound_estimate",
                        "source": "gateway_request",
                    },
                ),
                collection_id=collection_id,
                service_tier=service_tier,
                occurred_at=at,
            )
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 经 rule.calculate_exempt 取得 estimate，供 prepare 后续步骤使用
            estimate = rule.calculate_exempt()
        # 依据 rule.pricing_mode、GovernancePricingMode.PAYG 区分处理路径，保证 prepare 只执行适用分支
        if rule.pricing_mode is GovernancePricingMode.PAYG:
            # 经 Dict.get 取得 lower_tiers，供 prepare 后续步骤使用
            lower_tiers = {
                "ultrafast": ("priority", "default", "flex"),
                "priority": ("default", "flex"),
                "default": ("flex",),
            }.get(service_tier, ())
            # 逐轮处理 lower_tiers，使 prepare 按声明的范围推进
            for lower in lower_tiers:
                # 异步调用完成后保留 lower_rule，供 prepare 后续步骤使用
                lower_rule = await self._prices.bind(
                    unbound_rule, collection_id, lower, at, catalog_id=rule.catalog_snapshot["id"]
                )
                # 经 lower_rule.calculate_payg 取得 lower_estimate，供 prepare 后续步骤使用
                lower_estimate = lower_rule.calculate_payg(
                    billable_usage_from_normalized(
                        estimated_quantities, evidence={"quality": "upper_bound_estimate", "source": "gateway_request"}
                    ),
                    collection_id=collection_id,
                    service_tier=lower,
                    occurred_at=at,
                )
                # 经 FrozenAttemptPricing 取得 downgrade_quotes[lower]，供 prepare 后续步骤使用
                downgrade_quotes[lower] = FrozenAttemptPricing(
                    provider_id=provider_id,
                    provider_account_id=provider_account_id,
                    provider_model_id=provider_model_id,
                    collection_id=collection_id,
                    service_tier=lower,
                    rule=lower_rule,
                    estimate=lower_estimate,
                )
        # 将请求中的治理审批信息和模式写入带 checksum 的不可变策略快照。
        policy = {
            "mode": governance_mode,
            "reason": governance_exemption_reason,
            "approved_by_user_id": governance_exemption_approved_by_user_id,
            "approved_at": (
                governance_exemption_approved_at.isoformat() if governance_exemption_approved_at is not None else None
            ),
        }
        # 调用 canonical_digest 获取 policy['policy_checksum']，供后续业务分支继续处理。
        policy["policy_checksum"] = canonical_digest(policy)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return FrozenAttemptPricing(
            provider_id=provider_id,
            provider_account_id=provider_account_id,
            provider_model_id=provider_model_id,
            collection_id=collection_id,
            service_tier=service_tier,
            rule=rule,
            estimate=estimate,
            governance_policy=policy,
            downgrade_quotes=downgrade_quotes,
        )


# 业务意图：构建随 usage fact 持久化的不可变定价信封。
def frozen_usage_snapshot(
    pricing: FrozenAttemptPricing,
    valuation: GovernanceValuationSnapshot,
) -> dict[str, Any]:
    """
    构建随 usage fact 持久化的不可变定价信封。

    Args:
        pricing: dispatch 时冻结的路由定价快照。
        valuation: 根据实际用量计算出的结算估值。

    Returns:
        经过安全快照复制、可用于历史结算和更正的 JSON 对象。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return dict(
        safe_snapshot(
            {
                "attempt_pricing": pricing.to_snapshot(),
                "actual_valuation": valuation.to_json(),
            },
            field_name="governance_pricing_snapshot",
        )
    )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "FrozenAttemptPricing",
    "GatewayAttemptPricingService",
    "billable_usage_from_normalized",
    "frozen_usage_snapshot",
]
