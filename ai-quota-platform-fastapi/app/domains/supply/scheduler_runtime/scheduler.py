"""Deterministic, explainable ProviderAccount candidate selection.

（中文补充）选账户策略说明：
- 硬门槛先行：provider/pool/成员关系/凭证/配额/并发等任何一道硬闸不通过即
  BlockReason 屏蔽，完全不参与评分——评分的对象一定是“可用”的候选。
- 评分维度（scheduler._score）：priority（成员覆盖值或账户配置，数值小者优，
  按 1/(1+priority) 归一）、load（空闲并发比）、quota_capacity（剩余容量比）、
  quota_freshness（投影新鲜度）、health（1/(1+failure_score)，熔断半开再衰减到
  25%）、sticky_bonus（粘性路由固定加分）。权重来自 ScoreWeights（部署配置），
  核心权重之和为 1，再乘成员 weight（封顶 10）。
- 选择：按加权总分最高者胜出，同分取 account_id 较小者；ScoreBreakdown 完整
  记录每个维度得分，使“为何选该账户”可解释、可审计。
- 熔断/降权：circuit_state=open 直接屏蔽并携带 retry_at；half_open 在 health
  维度额外 ×0.25 降权；failure_score 越高 health 越低（降权），连续成功后会由
  运行时把 circuit_state 回退 closed。
"""

# 模块说明：实现 scheduler 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 replace 依赖，使 scheduler 使用标准接口完成其职责
from dataclasses import replace

# 装配 datetime 依赖，使 scheduler 使用标准接口完成其职责
from datetime import datetime

# 装配 ROUND_HALF_UP, Decimal 依赖，使 scheduler 使用标准接口完成其职责
from decimal import ROUND_HALF_UP, Decimal

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    ONE,
    ZERO,
    BlockReason,
    CandidateDecision,
    CandidateFacts,
    CandidateRepository,
    CredentialReadiness,
    FallbackPoolConfigurationError,
    NoSchedulableAccountError,
    PoolRoute,
    SchedulingRequest,
    SchedulingResult,
    ScoreBreakdown,
    ScoreWeights,
    UpstreamWindow,
    UpstreamWindowStatus,
    WindowType,
)


# 调用 Decimal 获取 _SCORE_QUANTUM，供后续业务分支继续处理。
_SCORE_QUANTUM = Decimal("0.000000000001")


# 业务意图：将评分值按固定量子四舍五入，便于稳定比较和审计展示。
def _score_decimal(value: Decimal) -> Decimal:
    """将评分值按固定量子四舍五入，便于稳定比较和审计展示。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.quantize(_SCORE_QUANTUM, rounding=ROUND_HALF_UP)


# 业务意图：仅保留严格晚于当前时间的重试时刻，过期值按无重试时间处理。
def _future(value: datetime | None, now: datetime) -> datetime | None:
    """仅保留严格晚于当前时间的重试时刻，过期值按无重试时间处理。"""

    # None 或已到达的时间不能指导未来等待，因此返回 None。
    return value if value is not None and value > now else None


# 业务意图：先执行硬闸过滤，再对可用候选进行可解释的加权选择。
class SupplyScheduler:
    """先执行硬闸过滤，再对可用候选进行可解释的加权选择。"""

    # 业务意图：保存候选仓储、评分权重和回退池深度上限。
    def __init__(
        self,
        repository: CandidateRepository,
        *,
        weights: ScoreWeights = ScoreWeights(),
        max_fallback_depth: int = 4,
    ) -> None:
        """保存候选仓储、评分权重和回退池深度上限。"""

        # 深度只能为非负整数；负数或 bool 无法表示有效的回退遍历上限。
        if isinstance(max_fallback_depth, bool) or not isinstance(max_fallback_depth, int) or max_fallback_depth < 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("max_fallback_depth must be a nonnegative integer")
        # 准备 self._repository，作为当前流程的中间状态或输出数据。
        self._repository = repository
        # 准备 self._weights，作为当前流程的中间状态或输出数据。
        self._weights = weights
        # 兜底链最大深度（默认 4）：限制 pool -> fallback_pool 的跳转次数，
        # 与环检测、provider 一致性校验一起，保证兜底图是“有界、同供应商、
        # 无环”的合法路径。
        self._max_fallback_depth = max_fallback_depth

    # 业务意图：沿池回退链读取候选，过滤硬闸并返回首个有资格池中的最高分账户。
    async def schedule(self, request: SchedulingRequest) -> SchedulingResult:
        """沿池回退链读取候选，过滤硬闸并返回首个有资格池中的最高分账户。"""

        # 准备 all_decisions，作为当前流程的中间状态或输出数据。
        all_decisions: list[CandidateDecision] = []
        # 准备 evaluated_pool_ids，作为当前流程的中间状态或输出数据。
        evaluated_pool_ids: list[int] = []
        # 调用 set 获取 visited_pool_ids，供后续业务分支继续处理。
        visited_pool_ids: set[int] = set()
        # 准备 current_pool_id，作为当前流程的中间状态或输出数据。
        current_pool_id = request.pool_id
        # 准备 expected_provider_id，作为当前流程的中间状态或输出数据。
        expected_provider_id: int | None = None
        # 准备 depth，作为当前流程的中间状态或输出数据。
        depth = 0

        # 循环每次只评估一个池；选中账户、没有回退或遇到配置错误时结束。
        while True:
            # 调用 load_pool_route 获取 route，供后续业务分支继续处理。
            route = await self._repository.load_pool_route(current_pool_id)
            # 准备 pool_path，作为当前流程的中间状态或输出数据。
            pool_path = (*evaluated_pool_ids, current_pool_id)
            # 路由缺失意味着回退图不完整，不能继续猜测供应商或账户范围。
            if route is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise FallbackPoolConfigurationError(
                    "fallback_pool_missing",
                    pool_path,
                )
            # 调用 _validate_route 完成当前阶段的外部交互或状态处理。
            self._validate_route(
                route,
                request=request,
                expected_pool_id=current_pool_id,
                expected_provider_id=expected_provider_id,
                pool_path=pool_path,
            )
            # 首个池确定供应商；后续回退必须保持相同供应商。
            if expected_provider_id is None:
                # 准备 expected_provider_id，作为当前流程的中间状态或输出数据。
                expected_provider_id = route.provider_id
            # 根据 current_pool_id in visited_pool_ids 选择对应业务分支。
            if current_pool_id in visited_pool_ids:
                # 已遍历池再次出现说明回退图成环，停止遍历并报告完整路径。
                raise FallbackPoolConfigurationError(
                    "fallback_pool_cycle",
                    pool_path,
                )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            visited_pool_ids.add(current_pool_id)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            evaluated_pool_ids.append(current_pool_id)

            # 调用 replace 获取 pool_request，供后续业务分支继续处理。
            pool_request = replace(request, pool_id=current_pool_id)
            # 调用 load_candidates 获取 facts，供后续业务分支继续处理。
            facts = await self._repository.load_candidates(pool_request)
            # 调用 _validate_candidates 完成当前阶段的外部交互或状态处理。
            self._validate_candidates(
                facts,
                route=route,
                pool_path=tuple(evaluated_pool_ids),
            )
            # 调用 tuple 获取 pool_decisions，供后续业务分支继续处理。
            pool_decisions = tuple(self._evaluate(item, pool_request) for item in facts)
            # 调用 extend 完成当前阶段的外部交互或状态处理。
            all_decisions.extend(pool_decisions)
            # 当前池选出得分最高的可用账户即返回；否则沿 fallback_pool 前进，
            # 并把此前全部决策原样带回结果，供调用方解释“为什么跳过这些池”。
            selected = self._select(pool_decisions)
            # 当前池有可用候选时立即返回，不继续读取回退池。
            if selected is not None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._result(
                    request=request,
                    decisions=tuple(all_decisions),
                    selected=selected,
                    evaluated_pool_ids=tuple(evaluated_pool_ids),
                )

            # 准备 fallback_pool_id，作为当前流程的中间状态或输出数据。
            fallback_pool_id = route.fallback_pool_id
            # 没有回退池时，返回所有决策和最早可重试时间（若有）。
            if fallback_pool_id is None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._result(
                    request=request,
                    decisions=tuple(all_decisions),
                    selected=None,
                    evaluated_pool_ids=tuple(evaluated_pool_ids),
                )
            # 根据 fallback_pool_id in visited_pool_ids 选择对应业务分支。
            if fallback_pool_id in visited_pool_ids:
                # 下一跳已在路径中，提前报告环而不是再次读取同一池。
                raise FallbackPoolConfigurationError(
                    "fallback_pool_cycle",
                    (*evaluated_pool_ids, fallback_pool_id),
                )
            # 根据 depth >= self._max_fallback_depth 选择对应业务分支。
            if depth >= self._max_fallback_depth:
                # 回退次数达到配置上限时停止，避免异常配置导致无限遍历。
                raise FallbackPoolConfigurationError(
                    "fallback_pool_depth_exceeded",
                    (*evaluated_pool_ids, fallback_pool_id),
                )
            # 准备 current_pool_id，作为当前流程的中间状态或输出数据。
            current_pool_id = fallback_pool_id
            # 当前池没有可用账户且回退合法，转到下一池继续评估。
            depth += 1

    # 业务意图：从有资格且有评分的候选中选择最高分；完全无候选时返回 None。
    @staticmethod
    def _select(
        decisions: tuple[CandidateDecision, ...],
    ) -> CandidateDecision | None:
        """从有资格且有评分的候选中选择最高分；完全无候选时返回 None。"""

        # 选择准则：仅从“可用（eligible 且有分）”候选中取加权总分最高者；
        # 同分时取 account_id 较小者（确定性，避免并发/多实例随机摇摆）。
        # 这就是“为何选该账户”的最终判定点——ScoreBreakdown 使每次打分可解释。
        eligible = tuple(decision for decision in decisions if decision.eligible and decision.score is not None)
        # 空集合没有可选账户；非空集合按总分和 account_id 的确定性键取最大值。
        return (
            max(
                eligible,
                key=lambda decision: (
                    decision.score.total if decision.score is not None else 0,
                    -decision.account_id,
                ),
            )
            if eligible
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        )

    # 业务意图：汇总候选决策、选中账户、已评估池和最早未来重试时间。
    @staticmethod
    def _result(
        *,
        request: SchedulingRequest,
        decisions: tuple[CandidateDecision, ...],
        selected: CandidateDecision | None,
        evaluated_pool_ids: tuple[int, ...],
    ) -> SchedulingResult:
        """汇总候选决策、选中账户、已评估池和最早未来重试时间。"""

        # 只收集严格晚于请求时间的 retry_at，并以最早时间指导调用方等待。
        retry_candidates = tuple(
            decision.retry_at
            for decision in decisions
            if decision.retry_at is not None and decision.retry_at > request.now
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SchedulingResult(
            selected_account_id=(selected.account_id if selected is not None else None),
            selected_pool_id=(selected.pool_id if selected is not None else None),
            decisions=decisions,
            retry_at=min(retry_candidates) if retry_candidates else None,
            evaluated_pool_ids=evaluated_pool_ids,
        )

    # 业务意图：校验回退路由的池身份、作用域和供应商一致性。
    @staticmethod
    def _validate_route(
        route: PoolRoute,
        *,
        request: SchedulingRequest,
        expected_pool_id: int,
        expected_provider_id: int | None,
        pool_path: tuple[int, ...],
    ) -> None:
        """校验回退路由的池身份、作用域和供应商一致性。"""

        # 当前路由必须对应正在读取的池 ID，防止仓储返回错链数据。
        if route.pool_id != expected_pool_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise FallbackPoolConfigurationError(
                "fallback_pool_identity_mismatch",
                pool_path,
            )
        # 所有回退池必须留在同一请求作用域，不能跨企业或系统范围跳转。
        if route.scope_key != request.scope_key:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise FallbackPoolConfigurationError(
                "fallback_pool_scope_mismatch",
                pool_path,
            )
        # 首个供应商确定后，后续池只能继续同一供应商的回退链。
        if expected_provider_id is not None and route.provider_id != expected_provider_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise FallbackPoolConfigurationError(
                "fallback_pool_provider_mismatch",
                pool_path,
            )

    # 业务意图：校验候选事实与当前路由的池、作用域和供应商字段一致。
    @staticmethod
    def _validate_candidates(
        facts: tuple[CandidateFacts, ...],
        *,
        route: PoolRoute,
        pool_path: tuple[int, ...],
    ) -> None:
        """校验候选事实与当前路由的池、作用域和供应商字段一致。"""

        # 任一候选越出当前路由边界都说明仓储或回退配置错误，采用 fail-closed。
        if any(
            item.pool_id != route.pool_id or item.scope_key != route.scope_key or item.provider_id != route.provider_id
            for item in facts
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise FallbackPoolConfigurationError(
                "fallback_candidate_route_mismatch",
                pool_path,
            )

    # 业务意图：执行调度并在没有选中账户时抛出带完整决策的领域错误。
    async def require_account(self, request: SchedulingRequest) -> SchedulingResult:
        """执行调度并在没有选中账户时抛出带完整决策的领域错误。"""

        # 调用 schedule 获取 result，供后续业务分支继续处理。
        result = await self.schedule(request)
        # None 表示所有池都没有可用账户；调用方需要异常中的阻断原因和 retry_at。
        if result.selected_account_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise NoSchedulableAccountError(result)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 业务意图：构造一个不可参与评分的阻断候选决策。
    def _blocked(
        self,
        facts: CandidateFacts,
        reason: BlockReason,
        *,
        blocked_window: WindowType | None = None,
        retry_at: datetime | None = None,
    ) -> CandidateDecision:
        """构造一个不可参与评分的阻断候选决策。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CandidateDecision(
            pool_id=facts.pool_id,
            provider_id=facts.provider_id,
            account_id=facts.account_id,
            availability_mode=facts.availability_mode,
            eligible=False,
            first_block_reason=reason,
            blocked_window=blocked_window,
            retry_at=retry_at,
            score=None,
            max_concurrency=facts.max_concurrency,
        )

    # 业务意图：按固定顺序检查候选硬闸，合格后计算评分。
    def _evaluate(
        self,
        facts: CandidateFacts,
        request: SchedulingRequest,
    ) -> CandidateDecision:
        """按固定顺序检查候选硬闸，合格后计算评分。"""

        # 每个 return 都保留首个失败闸门，后续条件不再覆盖更早原因。
        # 供应商、池、成员和指定供应商过滤依次缩小当前请求可用范围。
        if not facts.provider_active:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.PROVIDER_DISABLED)
        # 根据 not facts.pool_active 选择对应业务分支。
        if not facts.pool_active:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.POOL_DISABLED)
        # 根据 not facts.membership_enabled 选择对应业务分支。
        if not facts.membership_enabled:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.MEMBERSHIP_DISABLED)
        # 根据 request.pointed_provider_id is not None and facts.provider_id != request.pointed_… 选择对应业务分支。
        if request.pointed_provider_id is not None and facts.provider_id != request.pointed_provider_id:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.PROVIDER_DISABLED)
        # 根据 facts.supported_models is not None and request.requested_model not in facts.suppo… 选择对应业务分支。
        if facts.supported_models is not None and request.requested_model not in facts.supported_models:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.MODEL_UNSUPPORTED)
        # 根据 facts.manual_only 选择对应业务分支。
        if facts.manual_only:
            # 手工模式依赖本地窗口策略；找第一个缺失策略作为阻断原因。
            missing_local_policy = next(
                (
                    window_type
                    for window_type in request.required_windows
                    if window_type not in facts.local_policy_windows
                ),
                None,
            )
            # 所有请求窗口都有本地策略时才继续检查账户状态。
            if missing_local_policy is not None:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._blocked(
                    facts,
                    BlockReason.LOCAL_POLICY_MISSING,
                    blocked_window=missing_local_policy,
                )
        # 非手工且非 unlimited 模式必须有可用配额源；手工分支已完成自己的策略检查。
        elif facts.availability_mode != "unlimited" and not facts.quota_source_ready:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.QUOTA_SOURCE_INVALID)
        # 根据 facts.account_manual_status == 'disabled' 选择对应业务分支。
        if facts.account_manual_status == "disabled":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.ACCOUNT_DISABLED)
        # 根据 facts.account_manual_status == 'reauth_required' 选择对应业务分支。
        if facts.account_manual_status == "reauth_required":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(facts, BlockReason.ACCOUNT_REAUTH_REQUIRED)
        # 根据 facts.account_manual_status == 'credential_unreadable' 选择对应业务分支。
        if facts.account_manual_status == "credential_unreadable":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(
                facts,
                BlockReason.ACCOUNT_CREDENTIAL_UNREADABLE,
            )

        # 准备 credential_blocks，作为当前流程的中间状态或输出数据。
        credential_blocks = {
            CredentialReadiness.MISSING: BlockReason.CREDENTIAL_MISSING,
            CredentialReadiness.INACTIVE: BlockReason.CREDENTIAL_INACTIVE,
            CredentialReadiness.TYPE_MISMATCH: (BlockReason.CREDENTIAL_TYPE_MISMATCH),
            CredentialReadiness.EXPIRED: BlockReason.CREDENTIAL_EXPIRED,
            CredentialReadiness.REFRESHING: BlockReason.CREDENTIAL_REFRESHING,
            CredentialReadiness.BACKOFF: BlockReason.CREDENTIAL_BACKOFF,
            CredentialReadiness.INVALID: BlockReason.CREDENTIAL_INVALID,
        }
        # 调用 get 获取 credential_reason，供后续业务分支继续处理。
        credential_reason = credential_blocks.get(facts.credential_readiness)
        # READY 不在映射中；其他凭证状态立即阻断，并保留可能的恢复时间。
        if credential_reason is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(
                facts,
                credential_reason,
                retry_at=_future(facts.credential_recovery_at, request.now),
            )

        # 根据 facts.circuit_state == 'open' 选择对应业务分支。
        if facts.circuit_state == "open":
            # 打开熔断时完全不参与评分，只有冷却时间未来才提供 retry_at。
            retry_at = _future(facts.temp_unavailable_until, request.now)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(
                facts,
                BlockReason.CIRCUIT_OPEN,
                retry_at=retry_at,
            )
        # 调用 _future 获取 rate_limited_until，供后续业务分支继续处理。
        rate_limited_until = _future(facts.rate_limited_until, request.now)
        # 当前仍在限流窗口内时阻断；已过期的截止时间不会继续阻断。
        if rate_limited_until is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(
                facts,
                BlockReason.RATE_LIMITED,
                retry_at=rate_limited_until,
            )
        # 调用 _future 获取 temp_unavailable_until，供后续业务分支继续处理。
        temp_unavailable_until = _future(
            facts.temp_unavailable_until,
            request.now,
        )
        # 临时不可用截止时间未来时阻断，过期后继续进入额度检查。
        if temp_unavailable_until is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._blocked(
                facts,
                BlockReason.TEMP_UNAVAILABLE,
                retry_at=temp_unavailable_until,
            )

        # 根据 facts.availability_mode == 'prepaid_balance' 选择对应业务分支。
        if facts.availability_mode == "prepaid_balance":
            # 预付余额模式只检查独立余额投影，不把窗口额度当作余额替代品。
            if not facts.native_balances:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._blocked(facts, BlockReason.NATIVE_BALANCE_MISSING)
            # 调用 tuple 获取 fresh，供后续业务分支继续处理。
            fresh = tuple(item for item in facts.native_balances if item.stale_at > request.now)
            # 余额投影必须在 stale_at 之后仍新鲜；全部过期时阻断。
            if not fresh:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._blocked(facts, BlockReason.NATIVE_BALANCE_STALE)
            # 调用 tuple 获取 independently_usable，供后续业务分支继续处理。
            independently_usable = tuple(
                item
                for item in fresh
                if item.status in {UpstreamWindowStatus.AVAILABLE, UpstreamWindowStatus.WARNING}
                and item.remaining_value > (item.floor_value or ZERO)
            )
            # 至少一个余额资源状态可用且超过地板值，账户才可继续。
            if not independently_usable:
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._blocked(facts, BlockReason.NATIVE_BALANCE_FLOOR)

        # 根据 not facts.manual_only and facts.availability_mode == 'quota_windows' 选择对应业务分支。
        if not facts.manual_only and facts.availability_mode == "quota_windows":
            # 配额窗口模式按请求需要的窗口逐项评估；BALANCE 不参与此分支。
            by_window: dict[WindowType, UpstreamWindow] = {
                window.window_type: window for window in facts.windows if window.window_type is not WindowType.BALANCE
            }
            # 准备 window_blocks，作为当前流程的中间状态或输出数据。
            window_blocks: list[tuple[BlockReason, WindowType, datetime | None]] = []
            # 调用 tuple 获取 required_windows，供后续业务分支继续处理。
            required_windows = tuple(
                window_type for window_type in request.required_windows if window_type in facts.quota_required_windows
            )
            # 只检查配额源声明实际需要的请求窗口，未声明窗口不制造额外阻断。
            for window_type in required_windows:
                # 调用 get 获取 window，供后续业务分支继续处理。
                window = by_window.get(window_type)
                # 缺失窗口没有状态或恢复时间，记录阻断后检查下一个窗口。
                if window is None:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    window_blocks.append((BlockReason.WINDOW_MISSING, window_type, None))
                    # 根据当前条件调整循环控制流。
                    continue
                # 根据 window.status is UpstreamWindowStatus.CREDENTIAL_INVALID 选择对应业务分支。
                if window.status is UpstreamWindowStatus.CREDENTIAL_INVALID:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    window_blocks.append(
                        (
                            BlockReason.WINDOW_CREDENTIAL_INVALID,
                            window_type,
                            None,
                        )
                    )
                    # 根据当前条件调整循环控制流。
                    continue
                # 过期或标记 stale 的投影不能作为准入依据。
                if window.status is UpstreamWindowStatus.STALE or window.stale_at <= request.now:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    window_blocks.append((BlockReason.WINDOW_STALE, window_type, None))
                    # 根据当前条件调整循环控制流。
                    continue
                # UNKNOWN 或质量 unknown 表示无法可靠判断容量，先阻断并等待新观测。
                if window.status is UpstreamWindowStatus.UNKNOWN or window.quality == "unknown":
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    window_blocks.append((BlockReason.WINDOW_UNKNOWN, window_type, None))
                    # 根据当前条件调整循环控制流。
                    continue
                # 非 relay 观测的耗尽/零余量/满利用率表示窗口当前不能接收请求。
                if not window.relay_observation and (
                    window.status is UpstreamWindowStatus.EXHAUSTED
                    or window.remaining_value == ZERO
                    or window.utilization == ONE
                ):
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    window_blocks.append(
                        (
                            BlockReason.WINDOW_EXHAUSTED,
                            window_type,
                            _future(window.reset_at, request.now),
                        )
                    )
                    # 根据当前条件调整循环控制流。
                    continue
                # 非 relay 投影达到安全比例时，按保守容量阈值阻断并等待 reset_at。
                if (
                    not window.relay_observation
                    and window.utilization is not None
                    and window.utilization >= window.safety_ratio
                ):
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    window_blocks.append(
                        (
                            BlockReason.WINDOW_INSUFFICIENT,
                            window_type,
                            _future(window.reset_at, request.now),
                        )
                    )
            # 窗口阻断时返回首个原因和所有窗口共同可用的重试时间。
            if window_blocks:
                # 准备 (first_reason, first_window, _)，作为当前流程的中间状态或输出数据。
                first_reason, first_window, _ = window_blocks[0]
                # 调用 tuple 获取 recoveries，供后续业务分支继续处理。
                recoveries = tuple(item[2] for item in window_blocks)
                # 准备 retry_at，作为当前流程的中间状态或输出数据。
                retry_at = (
                    max(item for item in recoveries if item is not None)
                    if all(item is not None for item in recoveries)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else None
                )
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return self._blocked(
                    facts,
                    first_reason,
                    blocked_window=first_window,
                    retry_at=retry_at,
                )

        # 根据 facts.active_lease_count >= facts.max_concurrency 选择对应业务分支。
        if facts.active_lease_count >= facts.max_concurrency:
            # 并发已达上限：硬闸屏蔽（不参与评分），并给出下一个租约过期时刻
            # 作为 retry_at，调用方可精确等待空槽出现。
            return self._blocked(
                facts,
                BlockReason.CONCURRENCY_EXHAUSTED,
                retry_at=_future(facts.next_lease_expiry, request.now),
            )

        # 调用 _score 获取 score，供后续业务分支继续处理。
        score = self._score(facts, request)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return CandidateDecision(
            pool_id=facts.pool_id,
            provider_id=facts.provider_id,
            account_id=facts.account_id,
            availability_mode=facts.availability_mode,
            eligible=True,
            first_block_reason=None,
            blocked_window=None,
            retry_at=None,
            score=score,
            max_concurrency=facts.max_concurrency,
        )

    # 业务意图：计算候选的优先级、负载、容量、新鲜度、健康和粘性加权得分。
    def _score(
        self,
        facts: CandidateFacts,
        request: SchedulingRequest,
    ) -> ScoreBreakdown:
        """计算候选的优先级、负载、容量、新鲜度、健康和粘性加权得分。"""

        # 评分（全部归一化到 [0,1]，再按 ScoreWeights 加权）：
        # priority 数值越小越优；load = 空闲并发比；quota_capacity = 余额/窗口
        # 剩余容量比（取最小者，最紧张的一项决定容量维度）；quota_freshness =
        # 投影剩余寿命占比（取最小者）；health = 1/(1+failure_score)，熔断
        # half_open 再 ×0.25 降权。
        priority = ONE / (ONE + Decimal(facts.priority))
        # 准备 load，作为当前流程的中间状态或输出数据。
        load = Decimal(facts.max_concurrency - facts.active_lease_count) / Decimal(facts.max_concurrency)
        # 调用 set 获取 required，供后续业务分支继续处理。
        required = set(request.required_windows)
        # 准备 capacity_values，作为当前流程的中间状态或输出数据。
        capacity_values: list[Decimal] = []
        # 准备 freshness_values，作为当前流程的中间状态或输出数据。
        freshness_values: list[Decimal] = []
        # 只遍历请求要求的窗口；每个维度取最紧张窗口，避免平均值掩盖瓶颈。
        for window in facts.windows:
            # 非请求窗口不影响本次容量/新鲜度得分。
            if window.window_type not in required:
                # 根据当前条件调整循环控制流。
                continue
            # 根据 window.utilization is not None 选择对应业务分支。
            if window.utilization is not None:
                # 已有利用率时直接用 1-utilization 作为容量比例。
                capacity_values.append(ONE - window.utilization)
            # 根据 window.limit_value is not None and window.limit_value > ZERO and (window.remainin… 选择对应业务分支。
            elif window.limit_value is not None and window.limit_value > ZERO and window.remaining_value is not None:
                # 没有利用率但有正上限时，用剩余/上限计算并封顶在 1。
                capacity_values.append(min(ONE, window.remaining_value / window.limit_value))
            # 调用 Decimal 获取 lifetime，供后续业务分支继续处理。
            lifetime = Decimal(str((window.stale_at - window.observed_at).total_seconds()))
            # 调用 Decimal 获取 remaining，供后续业务分支继续处理。
            remaining = Decimal(str((window.stale_at - request.now).total_seconds()))
            # 根据 lifetime <= ZERO 选择对应业务分支。
            if lifetime <= ZERO:
                # 无正有效期无法计算新鲜度，按最差的零值处理。
                freshness_values.append(ZERO)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 剩余有效期按总生命周期归一化到 0..1。
                freshness_values.append(max(ZERO, min(ONE, remaining / lifetime)))
        # 没有容量输入时使用中性 0.5；没有新鲜度输入时使用保守 0。
        quota_capacity = min(capacity_values) if capacity_values else Decimal("0.5")
        # 准备 quota_freshness，作为当前流程的中间状态或输出数据。
        quota_freshness = min(freshness_values) if freshness_values else ZERO
        # 准备 health，作为当前流程的中间状态或输出数据。
        health = ONE / (ONE + Decimal(facts.failure_score))
        # 半开熔断允许探测但显著降权，避免压过健康账户。
        if facts.circuit_state == "half_open":
            # 调用 Decimal 获取 health，供后续业务分支继续处理。
            health *= Decimal("0.25")
        # 准备 sticky_bonus，作为当前流程的中间状态或输出数据。
        sticky_bonus = self._weights.sticky_bonus if facts.sticky else ZERO
        # 成员权重封顶 10：限制异常大的 weight 对总分的放大作用，避免单个高权重
        # 账户凭配置碾压全部健康度/容量信号。
        membership_weight = min(facts.weight, Decimal("10"))
        # 将核心维度按部署权重相加，再乘成员权重并追加粘性固定分。
        weighted_core = (
            priority * self._weights.priority
            + load * self._weights.load
            + quota_capacity * self._weights.quota_capacity
            + quota_freshness * self._weights.quota_freshness
            + health * self._weights.health
        )
        # 准备 total，作为当前流程的中间状态或输出数据。
        total = weighted_core * membership_weight + sticky_bonus
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ScoreBreakdown(
            priority=_score_decimal(priority),
            load=_score_decimal(load),
            quota_capacity=_score_decimal(quota_capacity),
            quota_freshness=_score_decimal(quota_freshness),
            health=_score_decimal(health),
            sticky_bonus=_score_decimal(sticky_bonus),
            membership_weight=_score_decimal(membership_weight),
            total=_score_decimal(total),
        )
