"""Outbox consumer and retry-safe background coordinators for costing.

成本域 Outbox 消费与可重试后台协调器。

网关成功与成本落账解耦：usage_valued 至少一次消费；补偿任务不写人为零成本。
"""

# 模块说明：实现 background 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 background 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass 依赖，使 background 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime, timedelta 依赖，使 background 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Any, Protocol 依赖，使 background 使用标准接口完成其职责
from typing import Any, Protocol

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope

# 复用共享边界 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import PaygCostCalculator, SubscriptionBillingSchedule

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    BillingCycleBoundary,
    CostEntryDraft,
    CostingError,
    CostMode,
    UsageValuedEvent,
    as_utc,
)


# 业务意图：成本消费所需的 UoW 端口。
class CostingUnitOfWorkPort(Protocol):
    """成本消费所需的 UoW 端口。"""

    # 准备 repository，作为当前流程的中间状态或输出数据。
    repository: Any

    # 业务意图：进入工作单元。
    async def __aenter__(self) -> CostingUnitOfWorkPort:
        """进入工作单元。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：退出工作单元。
    async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
        """退出工作单元。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：提交。
    async def commit(self) -> None:
        """提交。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：UoW 工厂端口。
class CostingUnitOfWorkFactoryPort(Protocol):
    """UoW 工厂端口。"""

    # 业务意图：创建 UoW。
    def __call__(self) -> CostingUnitOfWorkPort:
        """创建 UoW。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：单次 usage_valued 消费结果。
@dataclass(frozen=True)
class CostingConsumeResult:
    """单次 usage_valued 消费结果。"""

    # 准备 event_id，作为当前流程的中间状态或输出数据。
    event_id: str
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 entry_id，作为当前流程的中间状态或输出数据。
    entry_id: int | None = None
    # 准备 failure_code，作为当前流程的中间状态或输出数据。
    failure_code: str | None = None
    # 准备 replayed，作为当前流程的中间状态或输出数据。
    replayed: bool = False


# 业务意图：Consume `usage_valued` at least once without coupling gateway success to costing.
class UsageValuedCostingConsumer:
    """
    Consume `usage_valued` at least once without coupling gateway success to costing.

    至少一次消费 usage_valued，不把网关成功与成本落账耦合。
    """

    # 业务意图：注入 UoW 工厂。
    def __init__(self, unit_of_work_factory: CostingUnitOfWorkFactoryPort) -> None:
        """注入 UoW 工厂。"""
        # 准备 self._uow_factory，作为当前流程的中间状态或输出数据。
        self._uow_factory = unit_of_work_factory

    # 业务意图：按账户范围/成本模式路由：system 与零成本 not_applicable；订阅 pending；PAYG 计提或冲正。
    async def consume(
        self,
        *,
        event_id: str,
        payload_hash: str,
        payload: Mapping[str, Any],
    ) -> CostingConsumeResult:
        """按账户范围/成本模式路由：system 与零成本 not_applicable；订阅 pending；PAYG 计提或冲正。"""
        # 事件先恢复为不可变 usage-valued 合约，后续所有分支都以该快照为输入。
        event = UsageValuedEvent.from_outbox(event_id, payload_hash, payload)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._uow_factory() as uow:
            # 准备 repository，作为当前流程的中间状态或输出数据。
            repository = uow.repository
            # 调用 load_context 获取 context，供后续业务分支继续处理。
            context = await repository.load_context(event)

            # 系统账户不参与企业实际成本，直接 not_applicable
            if context.account_scope == "system":
                # system 账户若携带企业成本合同属于数据冲突，不能静默覆盖。
                if context.cost_version is not None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise CostingError("system_account_enterprise_cost_version_forbidden")
                # 调用 set_usage_projection 完成当前阶段的外部交互或状态处理。
                await repository.set_usage_projection(event, context=context, costing_status="not_applicable")
                # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
                await repository.rebuild_request_projection(
                    event.enterprise_id, event.request_id, at=event.accounted_at
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await uow.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return CostingConsumeResult(event_id, "not_applicable")

            # 根据 context.cost_version is None 选择对应业务分支。
            if context.cost_version is None:
                # 未冻结成本版本时保留 pending，等待合同补齐后再消费，不写猜测金额。
                await repository.set_usage_projection(
                    event,
                    context=context,
                    costing_status="pending",
                    failure_code="cost_version_missing",
                    failure_message="No cost version was frozen at dispatch",
                )
                # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
                await repository.rebuild_request_projection(
                    event.enterprise_id, event.request_id, at=event.accounted_at
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await uow.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return CostingConsumeResult(event_id, "pending", failure_code="cost_version_missing")

            # 准备 version，作为当前流程的中间状态或输出数据。
            version = context.cost_version
            # 根据 version.cost_mode is CostMode.ZERO_COST 选择对应业务分支。
            if version.cost_mode is CostMode.ZERO_COST:
                # Enterprise zero-cost is rejected by publication/membership. Keep this
                # explicit branch for historical facts created by an approved exception.
                await repository.set_usage_projection(event, context=context, costing_status="not_applicable")
                # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
                await repository.rebuild_request_projection(
                    event.enterprise_id, event.request_id, at=event.accounted_at
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await uow.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return CostingConsumeResult(event_id, "not_applicable")

            # 订阅成本待关账分摊，此处只标记 pending_subscription
            if version.cost_mode is CostMode.SUBSCRIPTION:
                # 订阅 usage 不在实时消费阶段入账，关账分摊服务会使用同一合同快照。
                projection = await repository.set_usage_projection(
                    event,
                    context=context,
                    costing_status="pending",
                    pending_subscription=True,
                )
                # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
                await repository.rebuild_request_projection(
                    event.enterprise_id, event.request_id, at=event.accounted_at
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await uow.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                # 仓储可能在锁定关账单元后恢复 valued，消费结果必须反映实际持久状态。
                status = projection["costing_status"] if isinstance(projection, dict) else projection.costing_status
                # 将 CostingConsumeResult、event_id、status 交还调用方，作为 consume 的处理结果
                return CostingConsumeResult(event_id, status)

            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 根据 event.accounting_kind == 'reversal' 选择对应业务分支。
                if event.accounting_kind == "reversal":
                    # reversal 必须等待原成本事实存在，再追加指向原 entry 的反向事实。
                    if context.reversal_target_usage_record_id is None:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise CostingError("cost_reversal_target_missing")
                    # 调用 get_cost_entry_for_usage 获取 original，供后续业务分支继续处理。
                    original = await repository.get_cost_entry_for_usage(
                        event.enterprise_id, context.reversal_target_usage_record_id
                    )
                    # 根据 original is None 选择对应业务分支。
                    if original is None:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise CostingError("cost_reversal_original_pending", retryable=True)
                    # 调用 reverse 获取 draft，供后续业务分支继续处理。
                    draft: CostEntryDraft | None = PaygCostCalculator.reverse(
                        event, original_entry_id=original.id, original=original.draft
                    )
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # PAYG 正向成本依赖企业 FX 快照，缺失时可重试而非按零成本继续。
                    if context.fx is None:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise CostingError("enterprise_fx_rate_missing", retryable=True)
                    # 调用 calculate 获取 draft，供后续业务分支继续处理。
                    draft = PaygCostCalculator.calculate(
                        event,
                        version=version,
                        fx=context.fx,
                        rounding_scale=context.rounding_scale,
                        rate_lines=context.rate_lines,
                        provider_model_id=context.provider_model_id,
                        service_tier=context.service_tier,
                    )
                # 根据 draft is None 选择对应业务分支。
                if draft is None:
                    # 供应商账单尚未到齐时只更新 pending 状态，保留后续补偿入口。
                    projection = await repository.set_usage_projection(
                        event,
                        context=context,
                        costing_status="pending",
                        failure_code="provider_statement_pending",
                    )
                    # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
                    await repository.rebuild_request_projection(
                        event.enterprise_id, event.request_id, at=event.accounted_at
                    )
                    # 调用 commit 完成当前阶段的外部交互或状态处理。
                    await uow.commit()
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    # 已由官方账单确认的 statement_only 用量，事件重放直接返回已计价。
                    status = projection["costing_status"] if isinstance(projection, dict) else projection.costing_status
                    # 将 CostingConsumeResult、event_id、status 交还调用方，作为 consume 的处理结果
                    return CostingConsumeResult(
                        event_id,
                        status,
                        failure_code="provider_statement_pending" if status == "pending" else None,
                    )
                # 调用 get_entry_by_idempotency 获取 existing，供后续业务分支继续处理。
                existing = await repository.get_entry_by_idempotency(event.enterprise_id, draft.idempotency_key)
                # append_entry 内部保证幂等；existing 仅用于向调用方标识本次是否为重放。
                persisted = await repository.append_entry(draft)
                # 调用 set_usage_projection 完成当前阶段的外部交互或状态处理。
                await repository.set_usage_projection(
                    event,
                    context=context,
                    costing_status="valued",
                    last_entry_id=persisted.id,
                )
                # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
                await repository.rebuild_request_projection(
                    event.enterprise_id, event.request_id, at=event.accounted_at
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await uow.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return CostingConsumeResult(
                    event_id,
                    "valued",
                    entry_id=persisted.id,
                    replayed=existing is not None,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except CostingError as error:
                # 可重试错误保持 pending，确定性错误标记 failed，二者都保留失败码供补偿筛选。
                await repository.set_usage_projection(
                    event,
                    context=context,
                    costing_status="pending" if error.retryable else "failed",
                    failure_code=error.code,
                    failure_message=error.message,
                )
                # 调用 rebuild_request_projection 完成当前阶段的外部交互或状态处理。
                await repository.rebuild_request_projection(
                    event.enterprise_id, event.request_id, at=event.accounted_at
                )
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await uow.commit()
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return CostingConsumeResult(
                    event_id,
                    "pending" if error.retryable else "failed",
                    failure_code=error.code,
                )


# 业务意图：补偿任务领取的待处理 outbox 事件。
@dataclass(frozen=True)
class PendingCostingEvent:
    """补偿任务领取的待处理 outbox 事件。"""

    # 准备 event_id，作为当前流程的中间状态或输出数据。
    event_id: str
    # 准备 payload_hash，作为当前流程的中间状态或输出数据。
    payload_hash: str
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload: Mapping[str, Any]


# 业务意图：待处理成本事件源端口。
class PendingCostingSourcePort(Protocol):
    """待处理成本事件源端口。"""

    # 业务意图：领取一批待处理事件。
    async def claim_pending(self, *, limit: int, at: datetime) -> tuple[PendingCostingEvent, ...]:
        """领取一批待处理事件。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：标记事件尝试结果。
    async def mark_attempted(self, event_id: str, *, status: str, at: datetime) -> None:
        """标记事件尝试结果。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：Retry missing-contract/FX/statement work without writing artificial zero cost.
class CostingCompensationWorker:
    """
    Retry missing-contract/FX/statement work without writing artificial zero cost.

    重试缺合同/汇率/账单场景，禁止写人为零成本。
    """

    # 业务意图：注入事件源与消费者。
    def __init__(
        self,
        source: PendingCostingSourcePort,
        consumer: UsageValuedCostingConsumer,
    ) -> None:
        """注入事件源与消费者。"""
        # 准备 self._source，作为当前流程的中间状态或输出数据。
        self._source = source
        # 准备 self._consumer，作为当前流程的中间状态或输出数据。
        self._consumer = consumer

    # 业务意图：领取并重放一批事件，返回状态计数。
    async def run_once(self, *, at: datetime, limit: int = 100) -> dict[str, int]:
        """领取并重放一批事件，返回状态计数。"""
        # 调用 as_utc 获取 now，供后续业务分支继续处理。
        now = as_utc(at)
        # 准备 counts，作为当前流程的中间状态或输出数据。
        counts = {"valued": 0, "pending": 0, "failed": 0, "not_applicable": 0}
        # limit 受上限保护，避免单轮补偿持有过多事件造成长事务。
        events = await self._source.claim_pending(limit=max(1, min(limit, 5000)), at=now)
        # 遍历 events，逐项执行当前集合的处理逻辑。
        for event in events:
            # 每条事件先由统一 consumer 重放，再回写 source 的尝试状态。
            result = await self._consumer.consume(
                event_id=event.event_id,
                payload_hash=event.payload_hash,
                payload=event.payload,
            )
            # 准备 counts[result.status]，作为当前流程的中间状态或输出数据。
            counts[result.status] += 1
            # 调用 mark_attempted 完成当前阶段的外部交互或状态处理。
            await self._source.mark_attempted(event.event_id, status=result.status, at=now)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return counts


# 业务意图：待物化的订阅计费日程定义。
@dataclass(frozen=True)
class SubscriptionScheduleDefinition:
    """待物化的订阅计费日程定义。"""

    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int
    # 准备 anchor_at，作为当前流程的中间状态或输出数据。
    anchor_at: datetime
    # 准备 timezone_name，作为当前流程的中间状态或输出数据。
    timezone_name: str
    # 准备 billing_interval，作为当前流程的中间状态或输出数据。
    billing_interval: str
    # 准备 interval_count，作为当前流程的中间状态或输出数据。
    interval_count: int
    # 准备 custom_billing_rrule，作为当前流程的中间状态或输出数据。
    custom_billing_rrule: str | None
    # 准备 next_cycle_no，作为当前流程的中间状态或输出数据。
    next_cycle_no: int


# 业务意图：订阅生命周期物化端口。
class SubscriptionLifecyclePort(Protocol):
    """订阅生命周期物化端口。"""

    # 业务意图：查询截至 through 需要扩展周期的日程。
    async def due_schedules(self, *, through: datetime) -> tuple[SubscriptionScheduleDefinition, ...]:
        """查询截至 through 需要扩展周期的日程。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：幂等追加计费周期，返回新建数。
    async def append_cycles(
        self,
        schedule: SubscriptionScheduleDefinition,
        cycles: tuple[BillingCycleBoundary, ...],
    ) -> int:
        """幂等追加计费周期，返回新建数。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：将宽限期结束的 open 单元置 ready。
    async def mark_finished_cycles_ready(self, *, at: datetime) -> int:
        """将宽限期结束的 open 单元置 ready。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：Idempotently materialize real billing cycles and move grace-expired units to ready.
class SubscriptionLifecycleWorker:
    """
    Idempotently materialize real billing cycles and move grace-expired units to ready.

    幂等物化真实计费周期，并将宽限期到期单元置为 ready。
    """

    # 业务意图：注入生命周期端口。
    def __init__(self, lifecycle: SubscriptionLifecyclePort) -> None:
        """注入生命周期端口。"""
        # 准备 self._lifecycle，作为当前流程的中间状态或输出数据。
        self._lifecycle = lifecycle

    # 业务意图：生成前瞻周期并推进 ready 状态。
    async def run_once(self, *, at: datetime, horizon_days: int = 400) -> dict[str, int]:
        """生成前瞻周期并推进 ready 状态。"""
        # 调用 as_utc 获取 now，供后续业务分支继续处理。
        now = as_utc(at)
        # 准备 through，作为当前流程的中间状态或输出数据。
        through = now + timedelta(days=max(1, min(horizon_days, 800)))
        # 准备 created，作为当前流程的中间状态或输出数据。
        created = 0
        # horizon 限制前瞻范围，逐个日程生成真实边界并由端口按键幂等追加。
        for schedule in await self._lifecycle.due_schedules(through=through):
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with item_scope("subscription_schedule", {"cost_version_id": schedule.cost_version_id}):
                # 调用 generate 获取 cycles，供后续业务分支继续处理。
                cycles = SubscriptionBillingSchedule.generate(
                    anchor_at=schedule.anchor_at,
                    through=through,
                    timezone_name=schedule.timezone_name,
                    billing_interval=schedule.billing_interval,
                    interval_count=schedule.interval_count,
                    custom_billing_rrule=schedule.custom_billing_rrule,
                    first_cycle_no=schedule.next_cycle_no,
                )
                # 调用 append_cycles 获取 created，供后续业务分支继续处理。
                created += await self._lifecycle.append_cycles(schedule, cycles)
        # 调用 mark_finished_cycles_ready 获取 ready，供后续业务分支继续处理。
        ready = await self._lifecycle.mark_finished_cycles_ready(at=now)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"created": created, "ready": ready}


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "CostingCompensationWorker",
    "CostingConsumeResult",
    "PendingCostingEvent",
    "PendingCostingSourcePort",
    "SubscriptionLifecyclePort",
    "SubscriptionLifecycleWorker",
    "SubscriptionScheduleDefinition",
    "UsageValuedCostingConsumer",
]
