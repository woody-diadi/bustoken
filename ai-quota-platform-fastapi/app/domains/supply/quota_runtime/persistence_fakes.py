"""内存版额度投影仓储，供确定性单测使用.

镜像 ``SqlAlchemyQuotaProjectionRepository`` 的幂等与 LWW 规则，不落库。

本文件是 ``QuotaProjectionRepository`` / ``SqlAlchemyQuotaProjectionRepository``
的内存桩，仅用于单元测试。
"""

# 模块说明：实现 persistence_fakes 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass 依赖，使 persistence_fakes 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 Any 依赖，使 persistence_fakes 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.domains.supply.quota_runtime.persistence，避免在本模块复制其规则
from app.domains.supply.quota_runtime.persistence import (
    PersistQuotaObservationCommand,
    QuotaProjectionConflictError,
    QuotaProjectionPersistenceResult,
    _evidence_hash,
    _evidence_payload,
)

# 复用共享边界 app.domains.supply.quota_runtime.possible_resets，避免在本模块复制其规则
from app.domains.supply.quota_runtime.possible_resets import (
    PossibleResetCounterState,
    next_possible_reset_counter,
)


# 业务意图：单资源投影的内存态.
@dataclass
class InMemoryResourceProjection:
    """单资源投影的内存态.

    Attributes:
        observation_id: 写入该投影的观测记录 ID。
        version: 投影版本号，每次成功更新递增。
        snapshot: 当前资源快照。
    """

    # 准备 observation_id，作为当前流程的中间状态或输出数据。
    observation_id: int
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot: Any
    # 准备 reset_count_cycle_id，作为当前流程的中间状态或输出数据。
    reset_count_cycle_id: int | None = None
    # 准备 current_cycle_reset_count，作为当前流程的中间状态或输出数据。
    current_cycle_reset_count: int | None = None
    # 准备 last_reset_marker，作为当前流程的中间状态或输出数据。
    last_reset_marker: str | None = None


# 业务意图：内存幂等观测 + last-write-wins 资源投影仓储.
class InMemoryQuotaProjectionRepository:
    """内存幂等观测 + last-write-wins 资源投影仓储.

    生命周期：接收观测结果 -> 按证据哈希去重 -> 按 observed_at 更新资源。

    模拟 ``QuotaProjectionRepository`` / ``SqlAlchemyQuotaProjectionRepository``；
    差异：不落库，异常时回滚内存快照以模拟事务。
    """

    # 业务意图：初始化空观测与资源存储.
    def __init__(self, *, reset_count_cycle_id: int | None = None) -> None:
        """初始化空观测与资源存储."""
        # 幂等键: (scope_key, account_id, evidence_hash, observed_at) -> (observation_id, evidence)
        self.observations: dict[tuple[str, int, str, object], tuple[int, Any]] = {}
        # 资源键: (scope_key, account_id, resource_key) -> 投影
        self.resources: dict[tuple[str, int, object], InMemoryResourceProjection] = {}
        # 准备 self._next_observation_id，作为当前流程的中间状态或输出数据。
        self._next_observation_id = 1
        # 准备 self.reset_count_cycle_id，作为当前流程的中间状态或输出数据。
        self.reset_count_cycle_id = reset_count_cycle_id

    # 业务意图：与 SQL 仓储字段名对齐的资源投影别名.
    @property
    def windows(self):
        """与 SQL 仓储字段名对齐的资源投影别名."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.resources

    # 业务意图：持久化观测（内存）；失败时整体回滚到进入前的快照.
    async def persist(self, command: PersistQuotaObservationCommand) -> QuotaProjectionPersistenceResult:
        """持久化观测（内存）；失败时整体回滚到进入前的快照.

        幂等键构成：scope_key + account_id + evidence_hash + observed_at。
        命中且证据一致视为观测重放；证据变更则冲突报错。

        Args:
            command: 持久化命令。

        Returns:
            应用/重放/陈旧资源集合与版本映射。

        Raises:
            QuotaProjectionConflictError: 重放证据变更或同 observed_at 资源不一致。
        """
        # 调用 dict 获取 before_observations，供后续业务分支继续处理。
        before_observations = dict(self.observations)
        # 准备 before_resources，作为当前流程的中间状态或输出数据。
        before_resources = {
            key: InMemoryResourceProjection(
                value.observation_id,
                value.version,
                value.snapshot,
                value.reset_count_cycle_id,
                value.current_cycle_reset_count,
                value.last_reset_marker,
            )
            for key, value in self.resources.items()
        }
        # 准备 before_next，作为当前流程的中间状态或输出数据。
        before_next = self._next_observation_id
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 准备 result，作为当前流程的中间状态或输出数据。
            result = command.result
            # 调用 _evidence_payload 获取 payload，供后续业务分支继续处理。
            payload = _evidence_payload(result)
            # 观测级幂等身份
            identity = (
                command.scope_key,
                result.account_id,
                _evidence_hash(result, payload),
                result.observed_at,
            )
            # 准备 evidence，作为当前流程的中间状态或输出数据。
            evidence = (result.source_code, command.source, result)
            # 准备 replayed_observation，作为当前流程的中间状态或输出数据。
            replayed_observation = identity in self.observations
            # 根据 replayed_observation 选择对应业务分支。
            if replayed_observation:
                # 准备 (observation_id, previous)，作为当前流程的中间状态或输出数据。
                observation_id, previous = self.observations[identity]
                # 根据 previous != evidence 选择对应业务分支。
                if previous != evidence:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise QuotaProjectionConflictError("quota observation replay changed immutable evidence")
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 准备 observation_id，作为当前流程的中间状态或输出数据。
                observation_id = self._next_observation_id
                # 准备 self._next_observation_id，作为当前流程的中间状态或输出数据。
                self._next_observation_id += 1
                # 准备 self.observations[identity]，作为当前流程的中间状态或输出数据。
                self.observations[identity] = (observation_id, evidence)

            # 调用 set 获取 applied，供后续业务分支继续处理。
            applied = set()
            # 调用 set 获取 replayed，供后续业务分支继续处理。
            replayed = set()
            # 调用 set 获取 stale，供后续业务分支继续处理。
            stale = set()
            # 准备 versions，作为当前流程的中间状态或输出数据。
            versions = {}
            # 遍历 result.resources，逐项执行当前集合的处理逻辑。
            for resource in result.resources:
                # 准备 identity_key，作为当前流程的中间状态或输出数据。
                identity_key = (command.scope_key, result.account_id, resource.key)
                # 调用 get 获取 projection，供后续业务分支继续处理。
                projection = self.resources.get(identity_key)
                # 根据 projection is None 选择对应业务分支。
                if projection is None:
                    # 调用 next_possible_reset_counter 获取 counter，供后续业务分支继续处理。
                    counter = next_possible_reset_counter(
                        is_weekly=resource.key.window_type.value == "weekly",
                        previous=None,
                        current=resource,
                        previous_state=None,
                        current_cycle_id=self.reset_count_cycle_id,
                    )
                    # 调用 InMemoryResourceProjection 获取 projection，供后续业务分支继续处理。
                    projection = InMemoryResourceProjection(
                        observation_id,
                        1,
                        resource,
                        counter.cycle_id,
                        counter.count,
                        counter.last_marker,
                    )
                    # 准备 self.resources[identity_key]，作为当前流程的中间状态或输出数据。
                    self.resources[identity_key] = projection
                    # 调用 add 完成当前阶段的外部交互或状态处理。
                    applied.add(resource.key)
                # 根据 projection.snapshot.observed_at > resource.observed_at 选择对应业务分支。
                elif projection.snapshot.observed_at > resource.observed_at:
                    # 已有更新观测：丢弃陈旧写入
                    stale.add(resource.key)
                # 根据 projection.snapshot.observed_at == resource.observed_at 选择对应业务分支。
                elif projection.snapshot.observed_at == resource.observed_at:
                    # 根据 projection.snapshot != resource 选择对应业务分支。
                    if projection.snapshot != resource:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise QuotaProjectionConflictError("quota resource changed at the same observed_at")
                    # 调用 add 完成当前阶段的外部交互或状态处理。
                    replayed.add(resource.key)
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 调用 next_possible_reset_counter 获取 counter，供后续业务分支继续处理。
                    counter = next_possible_reset_counter(
                        is_weekly=resource.key.window_type.value == "weekly",
                        previous=projection.snapshot,
                        current=resource,
                        previous_state=PossibleResetCounterState(
                            projection.reset_count_cycle_id,
                            projection.current_cycle_reset_count,
                            projection.last_reset_marker,
                        ),
                        current_cycle_id=self.reset_count_cycle_id,
                    )
                    # 准备 projection.observation_id，作为当前流程的中间状态或输出数据。
                    projection.observation_id = observation_id
                    # LWW：更新投影
                    projection.version += 1
                    # 准备 projection.snapshot，作为当前流程的中间状态或输出数据。
                    projection.snapshot = resource
                    # 准备 projection.reset_count_cycle_id，作为当前流程的中间状态或输出数据。
                    projection.reset_count_cycle_id = counter.cycle_id
                    # 准备 projection.current_cycle_reset_count，作为当前流程的中间状态或输出数据。
                    projection.current_cycle_reset_count = counter.count
                    # 准备 projection.last_reset_marker，作为当前流程的中间状态或输出数据。
                    projection.last_reset_marker = counter.last_marker
                    # 调用 add 完成当前阶段的外部交互或状态处理。
                    applied.add(resource.key)
                # 准备 versions[resource.key]，作为当前流程的中间状态或输出数据。
                versions[resource.key] = projection.version
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return QuotaProjectionPersistenceResult(
                observation_id=observation_id,
                observation_replayed=replayed_observation,
                applied_resources=frozenset(applied),
                replayed_resources=frozenset(replayed),
                stale_resources=frozenset(stale),
                resource_versions=versions,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 异常路径恢复内存状态，模拟事务回滚
            self.observations = before_observations
            # 准备 self.resources，作为当前流程的中间状态或输出数据。
            self.resources = before_resources
            # 准备 self._next_observation_id，作为当前流程的中间状态或输出数据。
            self._next_observation_id = before_next
            # 显式终止当前流程并向上层传递可识别的错误。
            raise


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["InMemoryQuotaProjectionRepository", "InMemoryResourceProjection"]
