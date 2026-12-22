"""
In-memory fakes for QUOTA-EQ rate resolution and immutable usage facts.

会计域测试替身（Fake）集合。

提供内存 Repository/UoW、费率目录与上游调用替身，隔离 DB 与真实 HTTP。

本文件是 ``SqlAlchemyAccountingRepository`` / ``SqlAlchemyAccountingUnitOfWork`` /
``SqlAlchemyRateCatalogSource`` 的内存桩，仅用于单元测试；不落库、无数据库行锁。
"""

# 模块说明：实现 fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 内存账务替身实现与生产相同的异步事务契约，供幂等事实和 outbox 测试使用。
from collections.abc import Awaitable

# 装配 dataclass 依赖，使 fakes 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 Any 依赖，使 fakes 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingKind,
    FactConflictError,
    ImmutableFactError,
    OutboxRecord,
    UsageFact,
)


# 业务意图：内存态假存储：保存用量事实与 outbox 事件列表。
@dataclass
class _State:
    """内存态假存储：保存用量事实与 outbox 事件列表。

    仅作为 UoW 工作副本，不是生产仓储。
    """

    # 准备 facts，作为当前流程的中间状态或输出数据。
    facts: dict[int, UsageFact]
    # 准备 fact_keys，作为当前流程的中间状态或输出数据。
    fact_keys: dict[tuple[int, str], int]
    # 准备 outbox，作为当前流程的中间状态或输出数据。
    outbox: dict[str, OutboxRecord]
    # 准备 next_fact_id，作为当前流程的中间状态或输出数据。
    next_fact_id: int = 1
    # 准备 next_outbox_id，作为当前流程的中间状态或输出数据。
    next_outbox_id: int = 1

    # 业务意图：浅拷贝字典容器，供 UoW 事务隔离与回滚。
    def clone(self) -> _State:
        """浅拷贝字典容器，供 UoW 事务隔离与回滚。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _State(
            facts=dict(self.facts),
            fact_keys=dict(self.fact_keys),
            outbox=dict(self.outbox),
            next_fact_id=self.next_fact_id,
            next_outbox_id=self.next_outbox_id,
        )


# 业务意图：测试用会计存储门面，暴露 facts/outbox 视图。
class FakeAccountingStore:
    """测试用会计存储门面，暴露 facts/outbox 视图。

    不是生产仓储；只为 ``FakeAccountingUnitOfWork`` 提供可提交的共享内存态。
    """

    # 业务意图：初始化底层 _State。
    def __init__(self) -> None:
        """初始化底层 _State。"""
        # 调用 _State 获取 self._state，供后续业务分支继续处理。
        self._state = _State({}, {}, {})

    # 业务意图：返回当前全部 UsageFact 元组快照。
    @property
    def facts(self) -> tuple[UsageFact, ...]:
        """返回当前全部 UsageFact 元组快照。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(self._state.facts[key] for key in sorted(self._state.facts))

    # 业务意图：返回当前全部 OutboxRecord 元组快照。
    @property
    def outbox_events(self) -> tuple[OutboxRecord, ...]:
        """返回当前全部 OutboxRecord 元组快照。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(self._state.outbox[key] for key in sorted(self._state.outbox))


# 业务意图：内存实现的 AccountingFactRepository，供单测使用。
class FakeAccountingRepository:
    """内存实现的 AccountingFactRepository，供单测使用。

    模拟 ``SqlAlchemyAccountingRepository`` 的幂等追加与冲突语义；
    差异：进程内 dict 存储，不落库、无行锁、无数据库唯一约束。
    """

    # 业务意图：绑定共享工作状态 _State。
    def __init__(self, state: _State) -> None:
        """绑定共享工作状态 _State。"""
        # 准备 self._state，作为当前流程的中间状态或输出数据。
        self._state = state

    # 业务意图：按 enterprise_id + fact_id 查询用量事实。
    async def get_fact(self, enterprise_id: int, fact_id: int) -> UsageFact | None:
        """按 enterprise_id + fact_id 查询用量事实。"""
        # 调用 get 获取 fact，供后续业务分支继续处理。
        fact = self._state.facts.get(fact_id)
        # 根据 fact is None or fact.context.enterprise_id != enterprise_id 选择对应业务分支。
        if fact is None or fact.context.enterprise_id != enterprise_id:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return fact

    # 业务意图：按企业与 fact_key 查询用量事实。
    async def get_fact_by_key(self, enterprise_id: int, fact_key: str) -> UsageFact | None:
        """按企业与 fact_key 查询用量事实。"""
        # 调用 get 获取 fact_id，供后续业务分支继续处理。
        fact_id = self._state.fact_keys.get((enterprise_id, fact_key))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self._state.facts.get(fact_id) if fact_id is not None else None

    # 业务意图：追加用量事实（内存自增 id）.
    async def append_fact(self, fact: UsageFact) -> UsageFact:
        """
        追加用量事实（内存自增 id）.

        幂等键为 fact_key；payload hash 冲突抛 FactConflictError。
        同一 attempt 仅允许一条 USAGE；冲正/替换目标不可重复。
        """
        # 调用 get_fact_by_key 获取 existing，供后续业务分支继续处理。
        existing = await self.get_fact_by_key(fact.context.enterprise_id, fact.fact_key)
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 根据 existing.fact_payload_hash != fact.fact_payload_hash 选择对应业务分支。
            if existing.fact_payload_hash != fact.fact_payload_hash:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise FactConflictError("usage_fact_payload_conflict")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return existing
        # 根据 fact.accounting_kind is AccountingKind.USAGE and any((row.context.enterprise_id =… 选择对应业务分支。
        if fact.accounting_kind is AccountingKind.USAGE and any(
            row.context.enterprise_id == fact.context.enterprise_id
            and row.context.provider_attempt_id == fact.context.provider_attempt_id
            and row.accounting_kind is AccountingKind.USAGE
            for row in self._state.facts.values()
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise FactConflictError("provider_attempt_usage_fact_exists")
        # 根据 fact.reversal_of_id is not None and any((row.context.enterprise_id == fact.contex… 选择对应业务分支。
        if fact.reversal_of_id is not None and any(
            row.context.enterprise_id == fact.context.enterprise_id and row.reversal_of_id == fact.reversal_of_id
            for row in self._state.facts.values()
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ImmutableFactError("usage_fact_already_reversed")
        # 根据 fact.replacement_of_id is not None and any((row.context.enterprise_id == fact.con… 选择对应业务分支。
        if fact.replacement_of_id is not None and any(
            row.context.enterprise_id == fact.context.enterprise_id and row.replacement_of_id == fact.replacement_of_id
            for row in self._state.facts.values()
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ImmutableFactError("usage_fact_already_replaced")
        # 调用 with_id 获取 persisted，供后续业务分支继续处理。
        persisted = fact.with_id(self._state.next_fact_id)
        # 准备 self._state.next_fact_id，作为当前流程的中间状态或输出数据。
        self._state.next_fact_id += 1
        # 准备 persisted_id，作为当前流程的中间状态或输出数据。
        persisted_id = persisted.id
        # 根据 persisted_id is None 选择对应业务分支。
        if persisted_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("usage_fact_id_missing")
        # 准备 self._state.facts[persisted_id]，作为当前流程的中间状态或输出数据。
        self._state.facts[persisted_id] = persisted
        # 准备 self._state.fact_keys[persisted.context.enterprise_id, pers…，作为当前流程的中间状态或输出数据。
        self._state.fact_keys[(persisted.context.enterprise_id, persisted.fact_key)] = persisted_id
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return persisted

    async def get_usage_outbox(self, enterprise_id: int, fact_id: int) -> OutboxRecord | None:
        """Read the original usage event by its immutable fact identity."""
        return next(
            (
                event
                for event in self._state.outbox.values()
                if event.enterprise_id == enterprise_id
                and event.aggregate_id == str(fact_id)
                and event.event_type == "usage_valued"
            ),
            None,
        )

    # 业务意图：追加 outbox 事件；event_id 幂等且校验 payload_hash。
    async def append_outbox(self, event: OutboxRecord) -> OutboxRecord:
        """追加 outbox 事件；event_id 幂等且校验 payload_hash。"""
        # 调用 get 获取 existing，供后续业务分支继续处理。
        existing = self._state.outbox.get(event.event_id)
        # 根据 existing is not None 选择对应业务分支。
        if existing is not None:
            # 根据 existing.payload_hash != event.payload_hash 选择对应业务分支。
            if existing.payload_hash != event.payload_hash:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise FactConflictError("outbox_payload_conflict")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return existing
        # 调用 OutboxRecord 获取 persisted，供后续业务分支继续处理。
        persisted = OutboxRecord(
            event_id=event.event_id,
            enterprise_id=event.enterprise_id,
            aggregate_id=event.aggregate_id,
            event_type=event.event_type,
            payload_version=event.payload_version,
            payload_hash=event.payload_hash,
            payload=event.payload,
            occurred_at=event.occurred_at,
            correction_group_key=event.correction_group_key,
            id=self._state.next_outbox_id,
        )
        # 准备 self._state.next_outbox_id，作为当前流程的中间状态或输出数据。
        self._state.next_outbox_id += 1
        # 准备 self._state.outbox[event.event_id]，作为当前流程的中间状态或输出数据。
        self._state.outbox[event.event_id] = persisted
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return persisted

    # 业务意图：判断目标 fact 是否已有冲正或替换事实。
    async def apply_estimate_correction(self, target: UsageFact, reversal: UsageFact, replacement: UsageFact) -> None:
        """Move the original estimate to the exact amount alongside the immutable facts."""
        # This fact-only store has no quota, cap or time-window projections.
        return None

    async def correction_exists(self, enterprise_id: int, target_fact_id: int) -> bool:
        """判断目标 fact 是否已有冲正或替换事实。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return any(
            row.context.enterprise_id == enterprise_id
            and (row.reversal_of_id == target_fact_id or row.replacement_of_id == target_fact_id)
            for row in self._state.facts.values()
        )


# 业务意图：内存 UoW：持有工作副本状态，commit 写回 store。
class FakeAccountingUnitOfWork:
    """内存 UoW：持有工作副本状态，commit 写回 store。

    模拟 ``AccountingUnitOfWork`` / ``SqlAlchemyAccountingUnitOfWork``；
    差异：clone 内存 dict 代替数据库事务，rollback 只丢弃未提交副本。
    """

    # 业务意图：基于 store 克隆工作状态并构造 repository。
    def __init__(self, store: FakeAccountingStore) -> None:
        """基于 store 克隆工作状态并构造 repository。"""
        # 准备 self._store，作为当前流程的中间状态或输出数据。
        self._store = store
        # 调用 clone 获取 self._working，供后续业务分支继续处理。
        self._working = store._state.clone()
        # 调用 FakeAccountingRepository 获取 self.repository，供后续业务分支继续处理。
        self.repository = FakeAccountingRepository(self._working)
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = False

    # 业务意图：进入上下文并返回 self。
    async def __aenter__(self) -> FakeAccountingUnitOfWork:
        """进入上下文并返回 self。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：异常且未完成时触发 rollback。
    async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
        """异常且未完成时触发 rollback。"""
        # 根据 exc_type is not None and (not self._completed) 选择对应业务分支。
        if exc_type is not None and not self._completed:
            # 调用 rollback 完成当前阶段的外部交互或状态处理。
            await self.rollback()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：将工作副本状态提交到共享 store。
    async def commit(self) -> None:
        """将工作副本状态提交到共享 store。"""
        # 准备 self._store._state，作为当前流程的中间状态或输出数据。
        self._store._state = self._working
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = True

    # 业务意图：标记完成，丢弃未提交变更（不恢复 store，因从未写回）。
    async def rollback(self) -> None:
        """标记完成，丢弃未提交变更（不恢复 store，因从未写回）。"""
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = True


# 业务意图：生成 FakeAccountingUnitOfWork 的工厂。
class FakeAccountingUnitOfWorkFactory:
    """生成 FakeAccountingUnitOfWork 的工厂。

    模拟 ``AccountingUnitOfWorkFactory`` / ``SqlAlchemyAccountingUnitOfWorkFactory``。
    """

    # 业务意图：绑定共享 store。
    def __init__(self, store: FakeAccountingStore) -> None:
        """绑定共享 store。"""
        # 准备 self.store，作为当前流程的中间状态或输出数据。
        self.store = store

    # 业务意图：创建新的 UoW 实例。
    def __call__(self) -> FakeAccountingUnitOfWork:
        """创建新的 UoW 实例。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return FakeAccountingUnitOfWork(self.store)


# 业务意图：测试用费率目录源，返回构造时注入的别名/目录/bundle。


# 业务意图：可脚本化的上游调用替身，支持固定响应、异常或回调。
class FakeUpstream:
    """可脚本化的上游调用替身，支持固定响应、异常或回调。

    模拟真实 HTTP 上游；差异：无网络，按脚本返回固定响应、异常或回调。
    """

    # 业务意图：设置默认响应并初始化调用计数与请求记录。
    def __init__(self, response: Any = None) -> None:
        """设置默认响应并初始化调用计数与请求记录。"""
        # 准备 self.response，作为当前流程的中间状态或输出数据。
        self.response = response
        # 准备 self.call_count，作为当前流程的中间状态或输出数据。
        self.call_count = 0
        # 准备 self.requests，作为当前流程的中间状态或输出数据。
        self.requests: list[dict[str, Any]] = []

    # 业务意图：记录请求后返回 response；支持 Exception / 同步或异步 Callable。
    async def __call__(self, payload: dict[str, Any]) -> Any:
        """记录请求后返回 response；支持 Exception / 同步或异步 Callable。"""
        # 准备 self.call_count，作为当前流程的中间状态或输出数据。
        self.call_count += 1
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.requests.append(dict(payload))
        # 根据 isinstance(self.response, Exception) 选择对应业务分支。
        if isinstance(self.response, Exception):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise self.response
        # 根据 callable(self.response) 选择对应业务分支。
        if callable(self.response):
            # 调用 response 获取 result，供后续业务分支继续处理。
            result = self.response(payload)
            # 根据 isinstance(result, Awaitable) 选择对应业务分支。
            if isinstance(result, Awaitable):
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return await result
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return result
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.response


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "FakeAccountingRepository",
    "FakeAccountingStore",
    "FakeAccountingUnitOfWork",
    "FakeAccountingUnitOfWorkFactory",
    "FakeUpstream",
]
