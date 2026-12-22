"""
Deterministic BE-05 fakes with transaction rollback and failure injection.

网关运行时测试替身：生命周期、上游与 outbox 投递。

本文件是 ``SqlAlchemyGatewayLifecycle`` / ``UpstreamPort`` / ``OutboxDeliveryPort``
的内存桩，供单元测试覆盖准入到恢复；不落库，可用 fail_at 注入失败。
"""

# 模块说明：实现 gateway_fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 gateway_fakes 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 replace 依赖，使 gateway_fakes 使用标准接口完成其职责
from dataclasses import replace

# 装配 datetime 依赖，使 gateway_fakes 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 gateway_fakes 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 gateway_fakes 使用标准接口完成其职责
from typing import Any

# 状态机替身也使用生产冻结契约，使重试/结算测试能发现快照恢复错误。
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing, billable_usage_from_normalized

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AdmissionCommand,
    AttemptLifecycleStatus,
    DispatchEvidence,
    GatewayAttemptState,
    GatewayRequestState,
    GatewayStateError,
    OutboxEnvelope,
    PrepareAttemptCommand,
    RecoveryDisposition,
    RecoveryEvidence,
    RequestLifecycleStatus,
    UpstreamDispatchCommand,
    outbound_payload_hash,
    upstream_idempotency_key,
)

# 测试原价只构造最小按量值对象，不模拟已删除的供应商价格表。
from app.domains.accounting.pricing_contracts import (
    GovernancePricingMode,
    GovernancePricingRuleSnapshot,
    NativeDimensionRateSnapshot,
    NativeUnitKind,
    PricingRuleScope,
)


# 业务意图：In-memory lifecycle that preserves the production transaction contract.
class FakeGatewayLifecycle:
    """
    In-memory lifecycle that preserves the production transaction contract.

    内存实现的网关生命周期端口，覆盖准入到恢复全链路。

    模拟 ``GatewayLifecyclePort`` / ``SqlAlchemyGatewayLifecycle``；
    差异：内存 dict 存储，用快照回滚模拟单事务，fail_at 注入失败，无数据库行锁。

    """

    # 准备 LOCK_ORDER，作为当前流程的中间状态或输出数据。
    LOCK_ORDER = ("quota", "provider_cap", "window", "lease", "attempt")

    # 业务意图：初始化内存请求/尝试状态与可选失败注入点。
    def __init__(self) -> None:
        """初始化内存请求/尝试状态与可选失败注入点。"""
        # 准备 self.requests，作为当前流程的中间状态或输出数据。
        self.requests: dict[str, GatewayRequestState] = {}
        # 准备 self.idempotency，作为当前流程的中间状态或输出数据。
        self.idempotency: dict[tuple[int, int, str, str], str] = {}
        # 准备 self.attempts，作为当前流程的中间状态或输出数据。
        self.attempts: dict[tuple[str, int], GatewayAttemptState] = {}
        # 每个逻辑请求只保存一份冻结报价，重试不能从实时规则重建。
        # 按逻辑请求保存准入报价，后续尝试共享它而非重新读取测试配置。
        self.pricings: dict[str, FrozenAttemptPricing] = {}
        # 准备 self.events，作为当前流程的中间状态或输出数据。
        self.events: list[str] = []
        # 准备 self.outbox，作为当前流程的中间状态或输出数据。
        self.outbox: dict[str, OutboxEnvelope] = {}
        # 准备 self.usage_amounts，作为当前流程的中间状态或输出数据。
        self.usage_amounts: dict[tuple[str, int], Decimal] = {}
        # 准备 self.evidence，作为当前流程的中间状态或输出数据。
        self.evidence: dict[tuple[str, int], DispatchEvidence] = {}
        # 准备 self.supply_settlements，作为当前流程的中间状态或输出数据。
        # 与生产 completed_at 的终结意图对应；供应提交之前请求保持 pending。
        self.supply_final_attempts: dict[tuple[str, int], bool] = {}
        # 为 __init__ 固定 self.supply_settlements 的成员与顺序，后续处理以此集合为边界
        self.supply_settlements: dict[tuple[str, int], Decimal] = {}
        # 准备 self.next_request，作为当前流程的中间状态或输出数据。
        self.next_request = 1
        # 准备 self.next_reservation，作为当前流程的中间状态或输出数据。
        self.next_reservation = 1
        # 准备 self.fail_at，作为当前流程的中间状态或输出数据。
        self.fail_at: str | None = None
        # 准备 self.retry_authorization_limit，作为当前流程的中间状态或输出数据。
        self.retry_authorization_limit: int | None = None
        # 调用 set 获取 self.invalid_resources，供后续业务分支继续处理。
        self.invalid_resources: set[tuple[str, int]] = set()

    # 业务意图：若配置了对应失败点则抛出，用于测试异常路径。
    def _failure(self, step: str) -> None:
        """若配置了对应失败点则抛出，用于测试异常路径。"""
        # 根据 self.fail_at == step 选择对应业务分支。
        if self.fail_at == step:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError(f"injected_{step}", status_code=503)

    # 业务意图：模拟准入落库：创建或重放 GatewayRequest。
    async def admit(self, command: AdmissionCommand) -> tuple[GatewayRequestState, bool]:
        """模拟准入落库：创建或重放 GatewayRequest。"""
        # 准备 identity，作为当前流程的中间状态或输出数据。
        identity = command.identity
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = None
        # 根据 identity.client_idempotency_key is not None 选择对应业务分支。
        if identity.client_idempotency_key is not None:
            # 准备 key，作为当前流程的中间状态或输出数据。
            key = (
                identity.enterprise_id,
                identity.access_key_id,
                identity.client_type,
                identity.client_idempotency_key,
            )
            # 调用 get 获取 existing_id，供后续业务分支继续处理。
            existing_id = self.idempotency.get(key)
            # 根据 existing_id is not None 选择对应业务分支。
            if existing_id is not None:
                # 准备 existing，作为当前流程的中间状态或输出数据。
                existing = self.requests[existing_id]
                # 根据 existing.identity.payload_hash != identity.payload_hash 选择对应业务分支。
                if existing.identity.payload_hash != identity.payload_hash:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError("idempotency_payload_conflict", status_code=409)
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return existing, True
        # 调用 _failure 完成当前阶段的外部交互或状态处理。
        self._failure("admission")
        # 准备 request_id，作为当前流程的中间状态或输出数据。
        request_id = f"req-{self.next_request:08d}"
        # 准备 self.next_request，作为当前流程的中间状态或输出数据。
        self.next_request += 1
        # 准备 pricing_input，作为当前流程的中间状态或输出数据。
        pricing_input = command.pricing_input
        # 调用 GatewayRequestState 获取 state，供后续业务分支继续处理。
        state = GatewayRequestState(
            request_id=request_id,
            identity=identity,
            status=RequestLifecycleStatus.ADMITTED,
            received_at=command.received_at,
            admitted_at=command.pricing_input.admitted_at,
            # 准入只冻结价格；额度预留推迟到具体尝试准备，避免未调度请求提前扣额。
            estimated_quota_eq=None,
            quota_reservation_id=None,
            admission_context=command.context,
            pricing_input=pricing_input,
        )
        # Use the same immutable monetary contract as production while keeping lifecycle I/O in memory.
        model_id = pricing_input.collection_alias.collection.id
        # 从路由候选复用供给身份；无路由上下文的纯单元场景使用稳定测试 ID。
        candidate = (
            (command.context.routing_candidate_snapshot.get("candidates") or [{}])[0]
            if command.context is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else {}
        )
        # 按此处筛选与映射规则准备 (provider, account, model)，限定后续处理的数据范围
        provider, account, model = (
            int(candidate.get(name, 1)) for name in ("provider_id", "provider_account_id", "provider_model_id")
        )
        # 使用明确的免费缓存维度与固定分母，保持状态机测试金额可手工复核。
        rule = GovernancePricingRuleSnapshot(
            id=401,
            enterprise_id=identity.enterprise_id,
            provider_id=provider,
            scope_type=PricingRuleScope.PROVIDER_DEFAULT,
            version_no=1,
            pricing_mode=GovernancePricingMode.PAYG,
            native_unit_kind=NativeUnitKind.CURRENCY,
            native_unit_code="CNY",
            native_to_quota_eq_rate=Decimal(1),
            upstream_billing_multiplier=Decimal(1),
            effective_from=pricing_input.admitted_at,
            checksum="a" * 64,
            catalog_snapshot={"id": 301},
            rate_lines=tuple(
                NativeDimensionRateSnapshot(dimension, "token", Decimal(1000), Decimal(price), model_id)
                for dimension, price in (
                    ("input_tokens", 1),
                    ("output_tokens", 2),
                    ("cache_read_tokens", 0),
                    ("cache_creation_tokens", 0),
                    ("reasoning_tokens", 0),
                )
            ),
        )
        # 以准入时点计算预估并保存整份契约，完成时只替换实际用量。
        estimate = rule.calculate_payg(
            billable_usage_from_normalized(pricing_input.estimated_quantities, evidence={}),
            collection_id=model_id,
            service_tier=pricing_input.normalized_service_tier,
            occurred_at=pricing_input.admitted_at,
        )
        # 经 FrozenAttemptPricing 取得 self.pricings[request_id]，供 admit 后续步骤使用
        self.pricings[request_id] = FrozenAttemptPricing(
            provider, account, model, model_id, pricing_input.normalized_service_tier, rule, estimate
        )
        # 准备 self.requests[request_id]，作为当前流程的中间状态或输出数据。
        self.requests[request_id] = state
        # 根据 key is not None 选择对应业务分支。
        if key is not None:
            # 准备 self.idempotency[key]，作为当前流程的中间状态或输出数据。
            self.idempotency[key] = request_id
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append(f"admit:{request_id}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return state, False

    # 业务意图：模拟准备 attempt 与派发命令。
    async def prepare_attempt(self, command: PrepareAttemptCommand) -> tuple[GatewayAttemptState, bool]:
        """模拟准备 attempt 与派发命令。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (command.request.request_id, command.attempt_no)
        # 调用 outbound_payload_hash 获取 payload_digest，供后续业务分支继续处理。
        payload_digest = outbound_payload_hash(command.outbound_body)
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self.attempts.get(key)
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 根据 existing.outbound_payload_hash != payload_digest 选择对应业务分支。
            if existing.outbound_payload_hash != payload_digest:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("attempt_payload_conflict")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return existing, True

        # Snapshot every mutated structure to model a single database UoW.
        snapshot = (
            dict(self.requests),
            dict(self.attempts),
            list(self.events),
        )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 遍历 self.LOCK_ORDER，逐项执行当前集合的处理逻辑。
            for step in self.LOCK_ORDER:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                self.events.append(f"lock:{step}:{command.request.request_id}:{command.attempt_no}")
                # 根据 step == 'quota' and command.attempt_no > 1 选择对应业务分支。
                if step == "quota" and command.attempt_no > 1:
                    # 根据 self.retry_authorization_limit is not None and command.attempt_no > self.retry_au… 选择对应业务分支。
                    if (
                        self.retry_authorization_limit is not None
                        and command.attempt_no > self.retry_authorization_limit
                    ):
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise GatewayStateError("quota_retry_insufficient", status_code=429)
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    self.events.append(f"quota_increase:{command.request.request_id}:{command.attempt_no}")
                # 调用 _failure 完成当前阶段的外部交互或状态处理。
                self._failure(step)
            # 准备 pricing_input，作为当前流程的中间状态或输出数据。
            pricing_input = command.request.pricing_input
            # 缺少准入输入则禁止创建尝试，替身也不得绕过生产快照要求。
            if pricing_input is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayStateError("request_admission_snapshot_missing", status_code=503)
            # 准备 collection_id，作为当前流程的中间状态或输出数据。
            collection_id = pricing_input.collection_alias.collection.id
            # 准备 reservation_id，作为当前流程的中间状态或输出数据。
            reservation_id = self.next_reservation
            # 准备 self.next_reservation，作为当前流程的中间状态或输出数据。
            self.next_reservation += 1
            # 调用 GatewayAttemptState 获取 attempt，供后续业务分支继续处理。
            attempt = GatewayAttemptState(
                request_id=command.request.request_id,
                attempt_no=command.attempt_no,
                status=AttemptLifecycleStatus.PREPARED,
                prepared_at=command.prepared_at,
                heartbeat_at=command.prepared_at,
                outbound_payload_hash=payload_digest,
                upstream_idempotency_key=upstream_idempotency_key(
                    command.request.request_id, command.attempt_no, payload_digest
                ),
                enterprise_id=command.request.identity.enterprise_id,
                provider_id=1,
                provider_scope_key=f"enterprise:{command.request.identity.enterprise_id}",
                provider_account_id=1,
                account_scope_key=f"enterprise:{command.request.identity.enterprise_id}",
                provider_model_id=1,
                served_collection_id=collection_id,
                valuation_model_id=collection_id,
                # 尝试记录沿用同一画像与准入快照，验证预留、结算引用的是同一份价格。
                quota_reservation_id=reservation_id,
                estimated_quota_eq=self.pricings[command.request.request_id].quota_eq_amount,
                pricing_snapshot=self.pricings[command.request.request_id].to_snapshot(),
                cost_resolution_status="missing",
            )
            # 准备 self.attempts[key]，作为当前流程的中间状态或输出数据。
            self.attempts[key] = attempt
            # 准备 current，作为当前流程的中间状态或输出数据。
            current = self.requests[command.request.request_id]
            # 调用 replace 获取 self.requests[current.request_id]，供后续业务分支继续处理。
            self.requests[current.request_id] = replace(
                current,
                billable_attempt_count=max(current.billable_attempt_count, command.attempt_no),
                quota_reservation_id=reservation_id,
                status=RequestLifecycleStatus.RESERVED,
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append(f"prepared:{command.request.request_id}:{command.attempt_no}")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return attempt, False
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 准备 (self.requests, self.attempts, self.events)，作为当前流程的中间状态或输出数据。
            self.requests, self.attempts, self.events = snapshot
            # 显式终止当前流程并向上层传递可识别的错误。
            raise

    # 业务意图：将 attempt 标记为 dispatching。
    async def mark_dispatching(self, attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """将 attempt 标记为 dispatching。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (attempt.request_id, attempt.attempt_no)
        # 准备 current，作为当前流程的中间状态或输出数据。
        current = self.attempts[key]
        # 根据 current.status is AttemptLifecycleStatus.DISPATCHING 选择对应业务分支。
        if current.status is AttemptLifecycleStatus.DISPATCHING:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return current
        # 根据 current.status is not AttemptLifecycleStatus.PREPARED 选择对应业务分支。
        if current.status is not AttemptLifecycleStatus.PREPARED:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("attempt_not_prepared")
        # 根据 key in self.invalid_resources 选择对应业务分支。
        if key in self.invalid_resources:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("attempt_resource_expired", status_code=409)
        # 调用 _failure 完成当前阶段的外部交互或状态处理。
        self._failure("dispatch_fence")
        # 调用 replace 获取 updated，供后续业务分支继续处理。
        updated = replace(
            current,
            status=AttemptLifecycleStatus.DISPATCHING,
            may_have_consumed=True,
            dispatch_started_at=at,
            heartbeat_at=at,
        )
        # 准备 self.attempts[key]，作为当前流程的中间状态或输出数据。
        self.attempts[key] = updated
        # 准备 request，作为当前流程的中间状态或输出数据。
        request = self.requests[attempt.request_id]
        # 调用 replace 获取 self.requests[attempt.request_id]，供后续业务分支继续处理。
        self.requests[attempt.request_id] = replace(request, status=RequestLifecycleStatus.UPSTREAM_RUNNING)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append(f"dispatching:{attempt.request_id}:{attempt.attempt_no}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated

    # 业务意图：刷新 attempt 心跳时间。
    async def heartbeat(self, attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """刷新 attempt 心跳时间。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (attempt.request_id, attempt.attempt_no)
        # 准备 current，作为当前流程的中间状态或输出数据。
        current = self.attempts[key]
        # 根据 current.status is not AttemptLifecycleStatus.DISPATCHING 选择对应业务分支。
        if current.status is not AttemptLifecycleStatus.DISPATCHING:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("attempt_not_dispatching")
        # 调用 replace 获取 updated，供后续业务分支继续处理。
        updated = replace(current, heartbeat_at=at)
        # 准备 self.attempts[key]，作为当前流程的中间状态或输出数据。
        self.attempts[key] = updated
        # 遍历 ('quota', 'provider_cap', 'window', 'lease', 'attempt')，逐项执行当前集合的处理逻辑。
        for resource in ("quota", "provider_cap", "window", "lease", "attempt"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append(f"heartbeat:{resource}:{attempt.request_id}:{attempt.attempt_no}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated

    # 业务意图：模拟用量入账与额度结算。
    async def account_usage(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState, Decimal]:
        """模拟用量入账与额度结算。"""
        # 根据 evidence.normalization is None 选择对应业务分支。
        if evidence.normalization is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("account_usage requires normalized usage")
        # usage fact + quota settlement + outbox + request projection are one UoW.
        state_snapshot = (
            dict(self.requests),
            dict(self.attempts),
            dict(self.outbox),
            dict(self.usage_amounts),
            list(self.events),
        )
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (request.request_id, attempt.attempt_no)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # Settlement uses actual normalized usage against the admission-frozen price.
            if attempt.pricing_snapshot is None:
                # 终止 account_usage 此条失败路径，将异常交给调用方决定后续处理
                raise GatewayStateError("payg_admission_snapshot_invalid")
            # 最终金额使用实际归一化用量，但必须从尝试中的冻结价格恢复。
            amount = (
                FrozenAttemptPricing.from_snapshot(attempt.pricing_snapshot)
                .value_actual(evidence.normalization.normalized_quantities, evidence={}, occurred_at=at)
                .quota_eq_amount
            )
            # 按事实键查询既有金额，重复完成事件不能产生第二笔账务。
            existing = self.usage_amounts.get(key)
            # 根据 existing is not None 选择对应业务分支。
            if existing is not None:
                # 根据 existing != amount 选择对应业务分支。
                if existing != amount:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayStateError("usage_fact_payload_conflict")
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self.requests[request.request_id], self.attempts[key], existing
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append(f"usage_fact:{request.request_id}:{attempt.attempt_no}")
            # 调用 _failure 完成当前阶段的外部交互或状态处理。
            self._failure("usage_fact")
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append(f"quota_settlement:{request.request_id}:{attempt.attempt_no}")
            # 调用 _failure 完成当前阶段的外部交互或状态处理。
            self._failure("quota_settlement")
            # 准备 event_payload，作为当前流程的中间状态或输出数据。
            event_payload = {
                "request_id": request.request_id,
                "attempt_no": attempt.attempt_no,
                "quota_eq_amount": format(amount, "f"),
            }
            # 调用 hashlib_digest 获取 payload_hash，供后续业务分支继续处理。
            payload_hash = hashlib_digest(event_payload)
            # 调用 hashlib_digest 获取 event_id，供后续业务分支继续处理。
            event_id = hashlib_digest(
                {"request_id": request.request_id, "attempt_no": attempt.attempt_no, "kind": "usage"}
            )
            # 调用 OutboxEnvelope 获取 self.outbox[event_id]，供后续业务分支继续处理。
            self.outbox[event_id] = OutboxEnvelope(event_id, payload_hash, event_payload)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append(f"outbox:{request.request_id}:{attempt.attempt_no}")
            # 调用 _failure 完成当前阶段的外部交互或状态处理。
            self._failure("outbox")
            # 准备 self.usage_amounts[key]，作为当前流程的中间状态或输出数据。
            self.usage_amounts[key] = amount
            # 准备 current_request，作为当前流程的中间状态或输出数据。
            current_request = self.requests[request.request_id]
            # 调用 replace 获取 updated_request，供后续业务分支继续处理。
            updated_request = replace(
                current_request,
                accumulated_quota_eq=current_request.accumulated_quota_eq + amount,
                # 财务事务完成后仍需等待供应事务提交，供恢复扫描重新领取。
                status=RequestLifecycleStatus.ACCOUNTING_PENDING,
                response_snapshot=evidence.payload,
            )
            # 调用 replace 获取 updated_attempt，供后续业务分支继续处理。
            updated_attempt = replace(
                self.attempts[key],
                status=AttemptLifecycleStatus.SUCCEEDED,
                first_byte_received=evidence.first_byte_received,
                # Accounting replay must retain the evidence transaction's original network observation.
                terminal_at=self.attempts[key].terminal_at or at,
                response_snapshot=evidence.payload,
            )
            # 准备 self.requests[request.request_id]，作为当前流程的中间状态或输出数据。
            # 所有可注入的财务失败已通过，保存供应事务完成后的目标状态。
            self.supply_final_attempts[key] = final_attempt
            # 保存 self.requests[request.request_id] 的阶段状态，供 account_usage 后续判断与输出复用
            self.requests[request.request_id] = updated_request
            # 准备 self.attempts[key]，作为当前流程的中间状态或输出数据。
            self.attempts[key] = updated_attempt
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return updated_request, updated_attempt, amount
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 准备 (self.requests, self.attempts, self.outbox, self.usage_amou…，作为当前流程的中间状态或输出数据。
            (
                self.requests,
                self.attempts,
                self.outbox,
                self.usage_amounts,
                self.events,
            ) = state_snapshot
            # 显式终止当前流程并向上层传递可识别的错误。
            raise

    # 业务意图：模拟持久化终态 usage 证据。
    async def persist_attempt_evidence(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """模拟持久化终态 usage 证据。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (request.request_id, attempt.attempt_no)
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self.evidence.get(key)
        # 根据 existing is not None and existing != evidence 选择对应业务分支。
        if existing is not None and existing != evidence:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("attempt_evidence_conflict")
        # 准备 self.evidence[key]，作为当前流程的中间状态或输出数据。
        self.evidence[key] = evidence
        # 调用 replace 获取 updated_attempt，供后续业务分支继续处理。
        updated_attempt = replace(
            self.attempts[key],
            status=AttemptLifecycleStatus.SUCCEEDED,
            first_byte_received=evidence.first_byte_received,
            # Match production's first terminal observation, including locally measured duration.
            terminal_at=self.attempts[key].terminal_at or at,
            latency_ms=self.attempts[key].latency_ms if self.attempts[key].terminal_at else attempt.latency_ms,
            response_snapshot=evidence.payload,
        )
        # 调用 replace 获取 updated_request，供后续业务分支继续处理。
        updated_request = replace(
            self.requests[request.request_id],
            status=RequestLifecycleStatus.ACCOUNTING_PENDING,
            response_snapshot=evidence.payload,
        )
        # 准备 self.attempts[key]，作为当前流程的中间状态或输出数据。
        self.attempts[key] = updated_attempt
        # 准备 self.requests[request.request_id]，作为当前流程的中间状态或输出数据。
        self.requests[request.request_id] = updated_request
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append(f"evidence:{request.request_id}:{attempt.attempt_no}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated_request, updated_attempt

    # 业务意图：无用量终态收尾（如上游 4xx 未消费）.
    async def finish_without_usage(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """无用量终态收尾（如上游 4xx 未消费）."""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (request.request_id, attempt.attempt_no)
        # 准备 current，作为当前流程的中间状态或输出数据。
        current = self.attempts[key]
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = (
            AttemptLifecycleStatus.CANCELLED
            if current.status is AttemptLifecycleStatus.PREPARED
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else AttemptLifecycleStatus.FAILED_PRE_FIRST_BYTE
        )
        # 调用 replace 获取 updated_attempt，供后续业务分支继续处理。
        # A later release/recovery preserves timing already frozen by the live attempt.
        updated_attempt = replace(
            current,
            status=status,
            terminal_at=current.terminal_at or at,
            latency_ms=current.latency_ms if current.terminal_at else attempt.latency_ms,
        )
        # 准备 current_request，作为当前流程的中间状态或输出数据。
        current_request = self.requests[request.request_id]
        # 调用 replace 获取 updated_request，供后续业务分支继续处理。
        updated_request = replace(
            current_request,
            status=(RequestLifecycleStatus.RELEASED if final_attempt else RequestLifecycleStatus.ADMITTED),
        )
        # 准备 self.attempts[key]，作为当前流程的中间状态或输出数据。
        self.attempts[key] = updated_attempt
        # 准备 self.requests[request.request_id]，作为当前流程的中间状态或输出数据。
        self.requests[request.request_id] = updated_request
        # 遍历 ('provider_cap', 'window', 'quota', 'lease')，逐项执行当前集合的处理逻辑。
        for resource in ("provider_cap", "window", "quota", "lease"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.events.append(f"release:{resource}:{request.request_id}:{attempt.attempt_no}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated_request, updated_attempt

    # 业务意图：标记 request/attempt 为 unknown_usage。
    async def mark_unknown(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        deadline_at: datetime,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """标记 request/attempt 为 unknown_usage。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (request.request_id, attempt.attempt_no)
        # 准备 current，作为当前流程的中间状态或输出数据。
        current = self.attempts[key]
        # 调用 dict 获取 pricing_rule，供后续业务分支继续处理。
        pricing_rule = dict(dict(current.pricing_snapshot or {}).get("pricing_rule") or {})
        # 调用 replace 获取 updated_attempt，供后续业务分支继续处理。
        updated_attempt = replace(
            current,
            status=AttemptLifecycleStatus.UNKNOWN_USAGE,
            may_have_consumed=True,
            reconciliation_required=True,
            unknown_usage_deadline_at=(None if pricing_rule.get("pricing_mode") == "credits" else deadline_at),
            # Unknown liability retains the observed interruption, not the eventual recovery time.
            terminal_at=current.terminal_at or at,
            latency_ms=current.latency_ms if current.terminal_at else attempt.latency_ms,
        )
        # 调用 replace 获取 updated_request，供后续业务分支继续处理。
        updated_request = replace(self.requests[request.request_id], status=RequestLifecycleStatus.UNKNOWN_USAGE)
        # 准备 self.attempts[key]，作为当前流程的中间状态或输出数据。
        self.attempts[key] = updated_attempt
        # 准备 self.requests[request.request_id]，作为当前流程的中间状态或输出数据。
        self.requests[request.request_id] = updated_request
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append(f"release:lease:{request.request_id}:{attempt.attempt_no}")
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append(f"retain:liability:{request.request_id}:{attempt.attempt_no}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return updated_request, updated_attempt

    # 业务意图：模拟供应侧结算钩子。
    async def settle_supply(self, attempt: GatewayAttemptState, *, confirmed_quota_eq: Decimal, at: datetime) -> None:
        """模拟供应侧结算钩子。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del at
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (attempt.request_id, attempt.attempt_no)
        # 调用 Decimal 获取 amount，供后续业务分支继续处理。
        amount = Decimal(confirmed_quota_eq)
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self.supply_settlements.get(key)
        # 根据 existing is not None and existing != amount 选择对应业务分支。
        if existing is not None and existing != amount:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("supply_settlement_conflict")
        # 准备 self.supply_settlements[key]，作为当前流程的中间状态或输出数据。
        # 模拟财务提交后供应提交前崩溃，必须留下可恢复请求。
        self._failure("supply_settlement")
        # 保存 current 的阶段状态，供 settle_supply 后续判断与输出复用
        current = self.requests[attempt.request_id]
        # 经 replace 取得 self.requests[attempt.request_id]，供 settle_supply 后续步骤使用
        self.requests[attempt.request_id] = replace(
            current,
            status=(
                RequestLifecycleStatus.ACCOUNTED
                if self.supply_final_attempts.get(key, True)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else RequestLifecycleStatus.ADMITTED
            ),
        )
        # 保存 self.supply_settlements[key] 的阶段状态，供 settle_supply 后续判断与输出复用
        self.supply_settlements[key] = amount
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append(f"supply_settlement:{attempt.request_id}:{attempt.attempt_no}")

    # 业务意图：返回可恢复的 stale/unknown 候选。
    async def recovery_candidates(
        self, *, stale_before: datetime, limit: int
    ) -> tuple[tuple[GatewayRequestState, GatewayAttemptState], ...]:
        """返回可恢复的 stale/unknown 候选。"""
        # 准备 candidates，作为当前流程的中间状态或输出数据。
        candidates = []
        # 遍历 sorted(self.attempts.values(), key=lambda item: (item.heartbeat_at, ite…，逐项执行当前集合的处理逻辑。
        for attempt in sorted(self.attempts.values(), key=lambda item: (item.heartbeat_at, item.attempt_no)):
            # 准备 request，作为当前流程的中间状态或输出数据。
            request = self.requests[attempt.request_id]
            # 根据 attempt.heartbeat_at <= stale_before and (attempt.status in {AttemptLifecycleStat… 选择对应业务分支。
            if attempt.heartbeat_at <= stale_before and (
                attempt.status
                in {
                    AttemptLifecycleStatus.PREPARED,
                    AttemptLifecycleStatus.DISPATCHING,
                    AttemptLifecycleStatus.UNKNOWN_USAGE,
                }
                or request.status is RequestLifecycleStatus.ACCOUNTING_PENDING
            ):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                candidates.append((request, attempt))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(candidates[:limit])

    # 业务意图：模拟恢复路径上的补入账。
    async def resume_accounting(
        self, request: GatewayRequestState, attempt: GatewayAttemptState, *, at: datetime
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """模拟恢复路径上的补入账。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (request.request_id, attempt.attempt_no)
        # 调用 get 获取 evidence，供后续业务分支继续处理。
        evidence = self.evidence.get(key)
        # 根据 evidence is None 选择对应业务分支。
        if evidence is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("accounting_evidence_missing", status_code=503)
        # 调用 account_usage 获取 (updated, updated_attempt, amount)，供后续业务分支继续处理。
        _updated, updated_attempt, amount = await self.account_usage(
            request,
            attempt,
            evidence,
            final_attempt=True,
            at=at,
        )
        # 调用 settle_supply 完成当前阶段的外部交互或状态处理。
        await self.settle_supply(updated_attempt, confirmed_quota_eq=amount, at=at)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.events.append(f"resume_accounting:{request.request_id}:{attempt.attempt_no}")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # 与生产实现一样，返回供应结算完成后的最新请求。
        return self.requests[request.request_id], updated_attempt


# 业务意图：网关运行时测试用上游端口。
class FakeUpstream:
    """网关运行时测试用上游端口。

    模拟 ``UpstreamPort``；差异：无真实网络，按脚本返回 dispatch/cancel/recover 结果。
    """

    # 业务意图：注入脚本化 dispatch/cancel/recover 行为。
    def __init__(self) -> None:
        """注入脚本化 dispatch/cancel/recover 行为。"""
        # 准备 self.dispatch_calls，作为当前流程的中间状态或输出数据。
        self.dispatch_calls: list[tuple[Mapping[str, Any], str, str]] = []
        # 准备 self.dispatch_commands，作为当前流程的中间状态或输出数据。
        self.dispatch_commands: list[UpstreamDispatchCommand] = []
        # 准备 self.dispatch_result，作为当前流程的中间状态或输出数据。
        self.dispatch_result: DispatchEvidence | BaseException | None = None
        # 调用 RecoveryEvidence 获取 self.recovery_result，供后续业务分支继续处理。
        self.recovery_result = RecoveryEvidence(RecoveryDisposition.UNKNOWN)
        # 调用 RecoveryEvidence 获取 self.cancel_result，供后续业务分支继续处理。
        self.cancel_result = RecoveryEvidence(RecoveryDisposition.UNKNOWN)

    # 业务意图：按脚本返回 DispatchResult 或抛 UpstreamDispatchError。
    async def dispatch(self, command: UpstreamDispatchCommand) -> DispatchEvidence:
        """按脚本返回 DispatchResult 或抛 UpstreamDispatchError。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.dispatch_commands.append(command)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.dispatch_calls.append((dict(command.outbound_body), command.protocol, command.upstream_idempotency_key))
        # 根据 isinstance(self.dispatch_result, BaseException) 选择对应业务分支。
        if isinstance(self.dispatch_result, BaseException):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise self.dispatch_result
        # 根据 self.dispatch_result is None 选择对应业务分支。
        if self.dispatch_result is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("fake upstream result is not configured")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.dispatch_result

    # 业务意图：记录取消并返回预置结果。
    async def cancel(self, attempt: GatewayAttemptState) -> RecoveryEvidence:
        """记录取消并返回预置结果。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del attempt
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.cancel_result

    # 业务意图：记录恢复探测并返回预置结果。
    async def recover(self, attempt: GatewayAttemptState) -> RecoveryEvidence:
        """记录恢复探测并返回预置结果。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del attempt
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.recovery_result


# 业务意图：测试用 outbox 投递端口。
class FakeOutboxDelivery:
    """测试用 outbox 投递端口。

    模拟 ``OutboxDeliveryPort``；差异：内存记录投递状态，可注入 publish 失败。
    """

    # 业务意图：初始化投递记录容器。
    def __init__(self, events: tuple[OutboxEnvelope, ...]) -> None:
        """初始化投递记录容器。"""
        # 准备 self.events，作为当前流程的中间状态或输出数据。
        self.events = {event.event_id: event for event in events}
        # 准备 self.delivered，作为当前流程的中间状态或输出数据。
        self.delivered: dict[str, str] = {}
        # 准备 self.failures，作为当前流程的中间状态或输出数据。
        self.failures: dict[str, int] = {}
        # 准备 self.fail_publish，作为当前流程的中间状态或输出数据。
        self.fail_publish = False

    # 业务意图：声明待投递事件。
    async def claim(self, *, limit: int) -> tuple[OutboxEnvelope, ...]:
        """声明待投递事件。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(event for event in self.events.values() if event.event_id not in self.delivered)[:limit]

    # 业务意图：模拟发布事件到下游。
    async def publish(self, event: OutboxEnvelope) -> None:
        """模拟发布事件到下游。"""
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self.delivered.get(event.event_id)
        # 根据 existing is not None and existing != event.payload_hash 选择对应业务分支。
        if existing is not None and existing != event.payload_hash:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("outbox_payload_conflict")
        # 根据 self.fail_publish 选择对应业务分支。
        if self.fail_publish:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("costing unavailable")

    # 业务意图：标记事件已投递。
    async def mark_delivered(self, event_id: str, payload_hash: str) -> None:
        """标记事件已投递。"""
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self.delivered.get(event_id)
        # 根据 existing is not None and existing != payload_hash 选择对应业务分支。
        if existing is not None and existing != payload_hash:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("outbox_payload_conflict")
        # 准备 self.delivered[event_id]，作为当前流程的中间状态或输出数据。
        self.delivered[event_id] = payload_hash

    # 业务意图：标记事件投递失败。
    async def mark_failed(self, event_id: str, payload_hash: str, error_code: str) -> None:
        """标记事件投递失败。"""
        # 清理不再需要的状态或资源，避免残留影响后续流程。
        del payload_hash, error_code
        # 准备 self.failures[event_id]，作为当前流程的中间状态或输出数据。
        self.failures[event_id] = self.failures.get(event_id, 0) + 1


# 业务意图：对文本做 sha256 hex，测试辅助。
def hashlib_digest(value: Mapping[str, Any]) -> str:
    """对文本做 sha256 hex，测试辅助。"""

    # 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
    from app.domains.accounting.contracts import canonical_digest

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return canonical_digest(dict(value))


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "FakeGatewayLifecycle",
    "FakeOutboxDelivery",
    "FakeUpstream",
]
