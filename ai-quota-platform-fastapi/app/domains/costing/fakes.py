"""In-memory costing adapters for deterministic unit and crash-recovery tests.

成本域内存测试替身（Fake）集合。

用于单测与崩溃恢复场景，模拟仓储/UoW/关账与待处理事件源，隔离真实数据库。

对应真实实现：``SqlAlchemyCostingRepository``、``SqlAlchemyCostingUnitOfWork``、
``PendingCostingSourcePort``、``SubscriptionCloseRepositoryPort``。
"""

# 模块说明：实现 fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 copy 依赖，使 fakes 使用标准接口完成其职责
import copy

# 装配 dataclass 依赖，使 fakes 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 fakes 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 fakes 使用标准接口完成其职责
from decimal import Decimal

# 复用共享边界 app.domains.costing.background，避免在本模块复制其规则
from app.domains.costing.background import PendingCostingEvent

# 复用共享边界 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    CloseUnitRef,
    CostEntryDraft,
    CostingError,
    SubscriptionCloseUnit,
    SubscriptionUsage,
    UsageValuedEvent,
)

# 复用共享边界 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import PersistedCostEntry, UsageCostContext


# 业务意图：内存成本仓储：条目幂等、投影重算与上下文字典。
class InMemoryCostingRepository:
    """内存成本仓储：条目幂等、投影重算与上下文字典。

    模拟 ``SqlAlchemyCostingRepository``；差异：dict 索引，不落库、无行锁。
    """

    # 业务意图：初始化空索引与自增分录 ID。
    def __init__(self) -> None:
        """初始化空索引与自增分录 ID。"""
        # 分别维护幂等键、主键和 usage 索引，复现生产仓储的三类查询语义。
        self.contexts: dict[int, UsageCostContext] = {}
        # 准备 self.entries，作为当前流程的中间状态或输出数据。
        self.entries: dict[tuple[int, str], PersistedCostEntry] = {}
        # 准备 self.entries_by_id，作为当前流程的中间状态或输出数据。
        self.entries_by_id: dict[int, PersistedCostEntry] = {}
        # 准备 self.entries_by_usage，作为当前流程的中间状态或输出数据。
        self.entries_by_usage: dict[tuple[int, int], list[int]] = {}
        # 准备 self.usage_projections，作为当前流程的中间状态或输出数据。
        self.usage_projections: dict[tuple[int, int], dict] = {}
        # 准备 self.request_projections，作为当前流程的中间状态或输出数据。
        self.request_projections: dict[tuple[int, str], dict] = {}
        # 准备 self._next_entry_id，作为当前流程的中间状态或输出数据。
        self._next_entry_id = 1

    # 业务意图：按 usage_record_id 取预设上下文。
    async def load_context(self, event: UsageValuedEvent) -> UsageCostContext:
        """按 usage_record_id 取预设上下文。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.contexts[event.usage_record_id]
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except KeyError as exc:
            # 测试替身与生产行为一致：上下文暂不可见应标记可重试，而非当成零成本。
            raise CostingError("usage_cost_context_not_found", retryable=True) from exc

    # 业务意图：幂等键查询。
    async def get_entry_by_idempotency(self, enterprise_id: int, idempotency_key: str) -> PersistedCostEntry | None:
        """幂等键查询。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.entries.get((enterprise_id, idempotency_key))

    # 业务意图：取用量首条关联分录。
    async def get_cost_entry_for_usage(self, enterprise_id: int, usage_record_id: int) -> PersistedCostEntry | None:
        """取用量首条关联分录。"""
        # 调用 get 获取 ids，供后续业务分支继续处理。
        ids = self.entries_by_usage.get((enterprise_id, usage_record_id), [])
        # 业务方只需原始计提作为冲正基准，因此返回该用量最早关联的分录。
        return self.entries_by_id[ids[0]] if ids else None

    # 业务意图：幂等追加；hash 冲突抛错。
    async def append_entry(self, draft: CostEntryDraft) -> PersistedCostEntry:
        """幂等追加；hash 冲突抛错。"""
        # 准备 key，作为当前流程的中间状态或输出数据。
        key = (draft.enterprise_id, draft.idempotency_key)
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self.entries.get(key)
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 根据 existing.draft.payload_hash != draft.payload_hash 选择对应业务分支。
            if existing.draft.payload_hash != draft.payload_hash:
                # 同一幂等键承载不同事实说明调用方重用了业务键，必须拒绝覆盖历史。
                raise CostingError("usage_cost_entry_payload_conflict")
            # 重试提交相同事实时直接复用原记录，不增加第二条分录。
            return existing
        # 调用 PersistedCostEntry 获取 persisted，供后续业务分支继续处理。
        persisted = PersistedCostEntry(self._next_entry_id, f"uce_{draft.payload_hash[:40]}", draft)
        # 准备 self._next_entry_id，作为当前流程的中间状态或输出数据。
        self._next_entry_id += 1
        # 准备 self.entries[key]，作为当前流程的中间状态或输出数据。
        self.entries[key] = persisted
        # 准备 self.entries_by_id[persisted.id]，作为当前流程的中间状态或输出数据。
        self.entries_by_id[persisted.id] = persisted
        # 根据 draft.usage_record_id is not None 选择对应业务分支。
        if draft.usage_record_id is not None:
            # 只有带 usage 归属的分录进入反向索引，idle/unallocated 仍保持单元级事实。
            self.entries_by_usage.setdefault((draft.enterprise_id, draft.usage_record_id), []).append(persisted.id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return persisted

    # 业务意图：更新用量投影并重算 recognized。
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
    ) -> dict:
        """更新用量投影并重算 recognized。"""
        # setdefault 保留已有状态字段，再由本次处理结果覆盖可变投影字段。
        value = self.usage_projections.setdefault(
            (event.enterprise_id, event.usage_record_id),
            {
                "enterprise_id": event.enterprise_id,
                "usage_record_id": event.usage_record_id,
                "provider_account_id": event.provider_account_id,
                "base_currency": context.base_currency,
                "recognized_base_cost": Decimal("0"),
                "statement_confirmed_base_cost": Decimal("0"),
            },
        )
        # 调用 update 完成当前阶段的外部交互或状态处理。
        # 模拟 SQL 仓储的终态保护，关账或账单确认后的重放不得回退。
        if value.get("costing_status") == "valued" and costing_status in {"pending", "failed"}:
            # 为 set_usage_projection 固定 (costing_status, pending_subscription) 的成员与顺序，后续处理以此集合为边界
            costing_status, pending_subscription = "valued", False
            # 保存 failure_code, failure_message 的阶段状态，供 set_usage_projection 后续判断与输出复用
            failure_code = failure_message = None
        # 通过 value.update 维护 set_usage_projection 的阶段集合，使后续成员处理基于最新状态
        value.update(
            costing_status=costing_status,
            pending_subscription_allocation=pending_subscription,
            failure_code=failure_code,
            failure_message=failure_message,
            last_cost_entry_id=last_entry_id,
        )
        # 调用 rebuild_usage_projection 完成当前阶段的外部交互或状态处理。
        await self.rebuild_usage_projection(event.enterprise_id, event.usage_record_id)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value

    # 业务意图：按关联分录重算用量 recognized。
    async def rebuild_usage_projection(self, enterprise_id: int, usage_record_id: int) -> dict | None:
        """按关联分录重算用量 recognized。"""
        # 调用 get 获取 value，供后续业务分支继续处理。
        value = self.usage_projections.get((enterprise_id, usage_record_id))
        # 根据 value is None 选择对应业务分支。
        if value is None:
            # 尚未建立投影时保持 no-op，调用方可在首次状态写入时再创建。
            return None
        # 调用 get 获取 entry_ids，供后续业务分支继续处理。
        entry_ids = self.entries_by_usage.get((enterprise_id, usage_record_id), [])
        # recognized 只看关联不可变分录的有符号净值，冲正会自然抵销原计提。
        value["recognized_base_cost"] = sum(
            (self.entries_by_id[item].draft.signed_base_amount for item in entry_ids),
            Decimal("0"),
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value

    # 业务意图：汇总企业下用量投影为请求级状态（测试简化版）。
    async def rebuild_request_projection(self, enterprise_id: int, request_id: str, *, at: datetime) -> dict:
        """汇总企业下用量投影为请求级状态（测试简化版）。"""
        # 准备 usage_ids，作为当前流程的中间状态或输出数据。
        usage_ids = [usage_id for usage_id, context in self.contexts.items() if context.enterprise_id == enterprise_id]
        # 准备 projections，作为当前流程的中间状态或输出数据。
        projections = [
            self.usage_projections[(enterprise_id, usage_id)]
            for usage_id in usage_ids
            if (enterprise_id, usage_id) in self.usage_projections
        ]
        # 测试替身按企业聚合已有用量投影；真实仓储还会按 request_id 关联请求维度。
        value = {
            "enterprise_id": enterprise_id,
            "request_id": request_id,
            "recognized_base_cost": sum((item["recognized_base_cost"] for item in projections), Decimal("0")),
            "pending_subscription_allocation_count": sum(
                bool(item["pending_subscription_allocation"]) for item in projections
            ),
            "costing_status": (
                # 失败优先于 pending，确保请求不会在仍有失败用量时显示为可用。
                "failed"
                if any(item["costing_status"] == "failed" for item in projections)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "pending"
                if any(item["costing_status"] == "pending" for item in projections)
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "valued"
            ),
            "rebuilt_at": at,
        }
        # 准备 self.request_projections[enterprise_id, request_id]，作为当前流程的中间状态或输出数据。
        self.request_projections[(enterprise_id, request_id)] = value
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value


# 业务意图：基于 deepcopy 快照的内存 UoW（未 commit 则回滚状态）。
class InMemoryCostingUnitOfWork:
    """基于 deepcopy 快照的内存 UoW（未 commit 则回滚状态）。

    模拟 ``SqlAlchemyCostingUnitOfWork`` / ``CostingUnitOfWorkPort``；
    差异：deepcopy 仓储状态代替数据库事务。
    """

    # 业务意图：绑定共享 repository。
    def __init__(self, repository: InMemoryCostingRepository) -> None:
        """绑定共享 repository。"""
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository = repository
        # 准备 self._snapshot，作为当前流程的中间状态或输出数据。
        self._snapshot: dict[str, object] | None = None
        # 准备 self._committed，作为当前流程的中间状态或输出数据。
        self._committed = False

    # 业务意图：快照 repository 内部状态。
    async def __aenter__(self) -> InMemoryCostingUnitOfWork:
        """快照 repository 内部状态。"""
        # 调用 deepcopy 获取 self._snapshot，供后续业务分支继续处理。
        self._snapshot = copy.deepcopy(self.repository.__dict__)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：未提交则恢复快照。
    async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
        """未提交则恢复快照。"""
        # 根据 not self._committed and self._snapshot is not None 选择对应业务分支。
        if not self._committed and self._snapshot is not None:
            # 未显式 commit 的退出（包括异常路径）恢复入口快照，模拟数据库回滚。
            self.repository.__dict__.clear()
            # 调用 update 完成当前阶段的外部交互或状态处理。
            self.repository.__dict__.update(self._snapshot)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：标记已提交，保留变更。
    async def commit(self) -> None:
        """标记已提交，保留变更。"""
        # Fake 不执行真实 flush/commit，只记录 UoW 是否允许退出时保留状态。
        self._committed = True


# 业务意图：共享同一 repository 的 UoW 工厂。
class InMemoryCostingUnitOfWorkFactory:
    """共享同一 repository 的 UoW 工厂。

    模拟 ``SqlAlchemyCostingUnitOfWorkFactory`` / ``CostingUnitOfWorkFactoryPort``。
    """

    # 业务意图：可选注入 repository。
    def __init__(self, repository: InMemoryCostingRepository | None = None) -> None:
        """可选注入 repository。"""
        # 准备 self.repository，作为当前流程的中间状态或输出数据。
        self.repository = repository or InMemoryCostingRepository()

    # 业务意图：创建 UoW。
    def __call__(self) -> InMemoryCostingUnitOfWork:
        """创建 UoW。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return InMemoryCostingUnitOfWork(self.repository)


# 业务意图：待处理事件尝试记录。
@dataclass
class PendingAttempt:
    """待处理事件尝试记录。

    仅测试辅助结构，不是生产模型。
    """

    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 attempted_at，作为当前流程的中间状态或输出数据。
    attempted_at: datetime


# 业务意图：内存待成本事件源。
class InMemoryPendingCostingSource:
    """内存待成本事件源。

    模拟 ``PendingCostingSourcePort``；差异：内存列表，无持久化、无认领锁。
    """

    # 业务意图：装入初始事件列表。
    def __init__(self, events: tuple[PendingCostingEvent, ...] = ()) -> None:
        """装入初始事件列表。"""
        # 调用 list 获取 self.events，供后续业务分支继续处理。
        self.events = list(events)
        # 准备 self.attempts，作为当前流程的中间状态或输出数据。
        self.attempts: dict[str, PendingAttempt] = {}

    # 业务意图：返回前 limit 条待处理事件。
    async def claim_pending(self, *, limit: int, at: datetime) -> tuple[PendingCostingEvent, ...]:
        """返回前 limit 条待处理事件。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(self.events[:limit])

    # 业务意图：记录尝试；终态 valued/not_applicable 时移除事件。
    async def mark_attempted(self, event_id: str, *, status: str, at: datetime) -> None:
        """记录尝试；终态 valued/not_applicable 时移除事件。"""
        # 调用 PendingAttempt 获取 self.attempts[event_id]，供后续业务分支继续处理。
        self.attempts[event_id] = PendingAttempt(status, at)
        # 根据 status in {'valued', 'not_applicable'} 选择对应业务分支。
        if status in {"valued", "not_applicable"}:
            # 终态事件从待处理队列移除；pending/failed 保留供下一轮重试。
            self.events = [event for event in self.events if event.event_id != event_id]


# 业务意图：订阅关账端口的内存实现。
class InMemorySubscriptionCloseRepository:
    """订阅关账端口的内存实现。

    模拟 ``SubscriptionCloseRepositoryPort``（生产由 ``SqlAlchemyCostingRepository`` 承担）；
    差异：固定关账单元与用量序列，不落库。
    """

    # 业务意图：固定关账单元与用量序列。
    def __init__(
        self,
        unit: SubscriptionCloseUnit,
        usages: tuple[SubscriptionUsage, ...],
    ) -> None:
        """固定关账单元与用量序列。"""
        # 准备 self.unit，作为当前流程的中间状态或输出数据。
        self.unit = unit
        # 固定排序使内存替身与生产游标查询保持确定性。
        self.usages = tuple(sorted(usages, key=lambda item: item.usage_record_id))
        # 准备 self.entries，作为当前流程的中间状态或输出数据。
        self.entries: dict[str, CostEntryDraft] = {}

    # 业务意图：首次准备时冻结水位与统计。
    async def prepare_close(self, unit_ref: CloseUnitRef, *, at: datetime) -> SubscriptionCloseUnit:
        """首次准备时冻结水位与统计。"""
        # 根据 unit_ref != self.unit.unit_ref 选择对应业务分支。
        if unit_ref != self.unit.unit_ref:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_close_unit_not_found")
        # 根据 self.unit.close_usage_cutoff_id is None and self.unit.status != 'closed' 选择对应业务分支。
        if self.unit.close_usage_cutoff_id is None and self.unit.status != "closed":
            # 只在首次准备时冻结最后一条用量；后续重试必须复用同一高水位。
            total = sum((usage.quota_eq_amount for usage in self.usages), Decimal("0"))
            # 准备 last，作为当前流程的中间状态或输出数据。
            last = self.usages[-1].usage_record_id if self.usages else None
            # 调用 SubscriptionCloseUnit 获取 self.unit，供后续业务分支继续处理。
            self.unit = SubscriptionCloseUnit(
                **{
                    **self.unit.__dict__,
                    "status": "closing",
                    "close_usage_cutoff_id": last or 1,
                    "total_usage_quota_eq": total,
                    "eligible_usage_count": len(self.usages),
                    "last_usage_record_id": last,
                }
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.unit

    # 业务意图：按游标切片用量。
    async def load_close_batch(
        self,
        unit: SubscriptionCloseUnit,
        *,
        after_usage_record_id: int | None,
        limit: int,
    ) -> tuple[SubscriptionUsage, ...]:
        """按游标切片用量。"""
        # 游标条件与 limit 模拟生产的 keyset 分页，避免重试重复处理已提交批次。
        return tuple(
            usage
            for usage in self.usages
            if after_usage_record_id is None or usage.usage_record_id > after_usage_record_id
        )[:limit]

    # 业务意图：幂等保存关账分录。
    async def append_close_entry(self, entry: CostEntryDraft) -> None:
        """幂等保存关账分录。"""
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self.entries.get(entry.idempotency_key)
        # 根据 existing is not None and existing.payload_hash != entry.payload_hash 选择对应业务分支。
        if existing is not None and existing.payload_hash != entry.payload_hash:
            # 同幂等键不同内容表示关账重算产生分歧，不能覆盖既有事实。
            raise CostingError("usage_cost_entry_payload_conflict")
        # 准备 self.entries[entry.idempotency_key]，作为当前流程的中间状态或输出数据。
        self.entries[entry.idempotency_key] = entry

    # 业务意图：更新单元游标/已分摊/状态。
    async def advance_close(
        self,
        unit_ref: CloseUnitRef,
        *,
        cursor: int | None,
        allocated_base_cost: Decimal,
        status: str,
        at: datetime,
    ) -> None:
        """更新单元游标/已分摊/状态。"""
        # 根据 unit_ref != self.unit.unit_ref 选择对应业务分支。
        if unit_ref != self.unit.unit_ref:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise CostingError("subscription_close_unit_not_found")
        # 状态、游标和金额作为同一快照替换，模拟生产事务中的原子推进。
        self.unit = SubscriptionCloseUnit(
            **{
                **self.unit.__dict__,
                "close_cursor_usage_record_id": cursor,
                "allocated_base_cost": allocated_base_cost,
                "status": status,
            }
        )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "InMemoryCostingRepository",
    "InMemoryCostingUnitOfWork",
    "InMemoryCostingUnitOfWorkFactory",
    "InMemoryPendingCostingSource",
    "InMemorySubscriptionCloseRepository",
]
