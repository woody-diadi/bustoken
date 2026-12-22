"""不变额度观测记录与 last-write-wins 原生资源投影。

本模块负责将 ``QuotaObservationResult`` 落库：观测证据幂等、窗口投影 LWW。
上游 ``reset_at`` 仍按原始状态保存；S7 仅在周额度提前恢复时维护当前订阅周期计数。
"""

# 模块说明：实现 persistence 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 persistence 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass 依赖，使 persistence 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime 依赖，使 persistence 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 persistence 使用标准接口完成其职责
from decimal import Decimal

# 装配 hashlib 依赖，使 persistence 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 persistence 使用标准接口完成其职责
import json

# 装配 MappingProxyType 依赖，使 persistence 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, Protocol 依赖，使 persistence 使用标准接口完成其职责
from typing import Any, Protocol

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import SubscriptionBillingCycle

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaObservation, AccountQuotaWindow

# 复用共享边界 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaObservationResult,
    QuotaObservationSource,
    QuotaObservationStatus,
    QuotaResourceKey,
    QuotaWindowSnapshot,
)

# 复用共享边界 app.domains.supply.quota_runtime.possible_resets，避免在本模块复制其规则
from app.domains.supply.quota_runtime.possible_resets import (
    PossibleResetCounterState,
    next_possible_reset_counter,
)


# 业务意图：校验并返回 (scope, scope_key)；system 与 enterprise 必须一致.
def _scope_parts(scope_key: str, enterprise_id: int | None) -> tuple[str, str]:
    """校验并返回 (scope, scope_key)；system 与 enterprise 必须一致."""
    # None 只允许 system scope，防止无企业 ID 的写入落到任意企业键。
    if enterprise_id is None:
        # system 记录必须使用固定 scope_key，不能把 system 伪装成 enterprise 键。
        if scope_key != "system":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("system quota persistence requires scope_key=system")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "system", "system"
    # 企业 ID 必须是排除 bool 的正整数，才能生成稳定 enterprise:<id> scope。
    if isinstance(enterprise_id, bool) or not isinstance(enterprise_id, int) or enterprise_id <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("enterprise quota persistence requires a positive enterprise_id")
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected = f"enterprise:{enterprise_id}"
    # 传入 scope_key 必须与企业 ID 派生值一致，避免跨企业写入窗口/观测。
    if scope_key != expected:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("enterprise quota persistence scope_key does not match enterprise_id")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return "enterprise", expected


# 业务意图：转为库内 naive UTC datetime（去掉 tzinfo）.
def _db_datetime(value: datetime | None) -> datetime | None:
    """转为库内 naive UTC datetime（去掉 tzinfo）."""
    # 可选时间缺失时保留 None，不为上游缺失的 reset_at 生成虚假时间。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # naive 时间没有可证明的时区，拒绝在持久化边界静默解释。
    if value.tzinfo is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("quota persistence timestamps must be timezone-aware")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.astimezone(UTC).replace(tzinfo=None)


# 业务意图：将库内或带时区时间规范为 aware UTC.
def _utc(value: datetime) -> datetime:
    """将库内或带时区时间规范为 aware UTC."""
    # 数据库读出的 naive 值按 UTC 解释；已有时区的值换算到统一 UTC 轴。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：将证据字段转为可 JSON 序列化的安全值.
def _json_value(value: Any) -> Any:
    """将证据字段转为可 JSON 序列化的安全值."""
    # Decimal 转字符串以保留金额精度。
    if isinstance(value, Decimal):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return str(value)
    # datetime 统一为带 Z 的 UTC ISO 文本，避免不同来源的时区表达不一致。
    if isinstance(value, datetime):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _utc(value).isoformat().replace("+00:00", "Z")
    # Enum-like 对象只接受字符串 value，其他对象继续走后面的容器/基础类型分支。
    if hasattr(value, "value") and isinstance(value.value, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.value
    # Mapping 和序列递归转换，保证嵌套证据也可稳定编码。
    if isinstance(value, Mapping):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {str(key): _json_value(item) for key, item in value.items()}
    # 根据 isinstance(value, (tuple, list)) 选择对应业务分支。
    if isinstance(value, (tuple, list)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [_json_value(item) for item in value]
    # 根据 isinstance(value, (str, int, bool)) or value is None 选择对应业务分支。
    if isinstance(value, (str, int, bool)) or value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # 未登记类型没有安全的证据序列化方式，显式失败而不是写入 repr。
    raise TypeError(f"unsupported quota evidence value: {type(value).__name__}")


# 业务意图：构造红行后的不变证据载荷（含 resources 排序键）.
def _evidence_payload(result: QuotaObservationResult) -> dict[str, Any]:
    """构造红行后的不变证据载荷（含 resources 排序键）."""
    # failure 只在结果携带失败对象时序列化；成功/部分结果保留 None。
    return {
        "status": result.status.value,
        "source_version": result.source_version,
        "metadata": _json_value(result.metadata),
        "failure": (
            {
                "category": result.failure.category.value,
                "code": result.failure.code,
                "retryable": result.failure.retryable,
                "retry_at": _json_value(result.failure.retry_at),
                "details": _json_value(result.failure.details),
            }
            if result.failure is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None
        ),
        "resources": {
            f"{resource.window_type.value}:{resource.native_resource_code}": {
                "window_type": resource.window_type.value,
                "native_resource_code": resource.native_resource_code,
                "status": resource.status.value,
                "limit_value": _json_value(resource.limit_value),
                "used_value": _json_value(resource.used_value),
                "remaining_value": _json_value(resource.remaining_value),
                "utilization": _json_value(resource.utilization),
                "unit": resource.unit,
                "reset_at": _json_value(resource.reset_at),
                "source": resource.source.value,
                "quality": resource.quality.value,
                "attributes": _json_value(resource.attributes),
            }
            for resource in sorted(result.resources, key=lambda item: item.key)
        },
    }


# 业务意图：幂等证据哈希：优先使用 result.payload_hash，否则对 payload 做 SHA-256.
def _evidence_hash(result: QuotaObservationResult, payload: Mapping[str, Any]) -> str:
    """幂等证据哈希：优先使用 result.payload_hash，否则对 payload 做 SHA-256."""
    # 上游已提供可信 payload_hash 时沿用它，否则对规范载荷计算摘要。
    if result.payload_hash is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result.payload_hash
    # 调用 encode 获取 canonical，供后续业务分支继续处理。
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(canonical).hexdigest()


# 业务意图：将快照映射为 AccountQuotaWindow 可写入字段.
def _resource_values(resource: QuotaWindowSnapshot) -> dict[str, Any]:
    """将快照映射为 AccountQuotaWindow 可写入字段."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "status": resource.status.value,
        "limit_value": resource.limit_value,
        "used_value": resource.used_value,
        "remaining_value": resource.remaining_value,
        "utilization": resource.utilization,
        "unit": resource.unit,
        "reset_at": _db_datetime(resource.reset_at),
        "observed_at": _db_datetime(resource.observed_at),
        "stale_at": _db_datetime(resource.stale_at),
        "source": resource.source.value,
        "quality": resource.quality.value,
        "attributes": _json_value(resource.attributes),
    }


# 业务意图：读取现有窗口的当前订阅周期计数状态。
def _reset_counter_state(row: AccountQuotaWindow) -> PossibleResetCounterState:
    """读取现有窗口的当前订阅周期计数状态。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return PossibleResetCounterState(
        cycle_id=row.reset_count_cycle_id,
        count=row.current_cycle_reset_count,
        last_marker=row.last_reset_marker,
    )


# 业务意图：在已锁定的窗口行上写入计数状态。
def _apply_reset_counter_state(
    row: AccountQuotaWindow,
    state: PossibleResetCounterState,
) -> None:
    """在已锁定的窗口行上写入计数状态。"""
    # 准备 row.reset_count_cycle_id，作为当前流程的中间状态或输出数据。
    row.reset_count_cycle_id = state.cycle_id
    # 准备 row.current_cycle_reset_count，作为当前流程的中间状态或输出数据。
    row.current_cycle_reset_count = state.count
    # 准备 row.last_reset_marker，作为当前流程的中间状态或输出数据。
    row.last_reset_marker = state.last_marker


# 业务意图：持久化命令：范围 + 来源渠道 + 观测结果.
@dataclass(frozen=True)
class PersistQuotaObservationCommand:
    """持久化命令：范围 + 来源渠道 + 观测结果."""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: QuotaObservationSource
    # 准备 result，作为当前流程的中间状态或输出数据。
    result: QuotaObservationResult

    # 业务意图：校验 scope 与 source 枚举.
    def __post_init__(self) -> None:
        """校验 scope 与 source 枚举."""
        # 调用 _scope_parts 完成当前阶段的外部交互或状态处理。
        _scope_parts(self.scope_key, self.enterprise_id)
        # source 必须来自受控枚举，避免把任意渠道字符串写入观测记录。
        if not isinstance(self.source, QuotaObservationSource):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("quota observation source is invalid")


# 业务意图：持久化结果：观测 ID、重放/应用/陈旧资源集合。
@dataclass(frozen=True)
class QuotaProjectionPersistenceResult:
    """持久化结果：观测 ID、重放/应用/陈旧资源集合。"""

    # 准备 observation_id，作为当前流程的中间状态或输出数据。
    observation_id: int
    # 准备 observation_replayed，作为当前流程的中间状态或输出数据。
    observation_replayed: bool
    # 准备 applied_resources，作为当前流程的中间状态或输出数据。
    applied_resources: frozenset[QuotaResourceKey]
    # 准备 replayed_resources，作为当前流程的中间状态或输出数据。
    replayed_resources: frozenset[QuotaResourceKey]
    # 准备 stale_resources，作为当前流程的中间状态或输出数据。
    stale_resources: frozenset[QuotaResourceKey]
    # 准备 resource_versions，作为当前流程的中间状态或输出数据。
    resource_versions: Mapping[QuotaResourceKey, int]

    # 业务意图：校验 observation_id 并冻结 resource_versions 为只读.
    def __post_init__(self) -> None:
        """校验 observation_id 并冻结 resource_versions 为只读."""
        # 持久化结果必须关联真实正数观测 ID。
        if self.observation_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("observation_id must be positive")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "resource_versions", MappingProxyType(dict(self.resource_versions)))


# 业务意图：幂等冲突：同一证据键下内容变更或同 observed_at 不一致.
class QuotaProjectionConflictError(RuntimeError):
    """幂等冲突：同一证据键下内容变更或同 observed_at 不一致."""

    # 执行当前业务语句，保持流程状态和副作用可追踪。
    pass


# 业务意图：额度投影仓储协议.
class QuotaProjectionRepository(Protocol):
    """额度投影仓储协议."""

    # 业务意图：持久化观测命令.
    async def persist(
        self,
        command: PersistQuotaObservationCommand,
    ) -> QuotaProjectionPersistenceResult:
        """持久化观测命令."""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：投影应用服务：委托仓储 persist，便于测试替换.
class AccountQuotaProjectionService:
    """投影应用服务：委托仓储 persist，便于测试替换."""

    # 业务意图：注入投影仓储.
    def __init__(self, repository: QuotaProjectionRepository) -> None:
        """注入投影仓储."""
        # 准备 self._repository，作为当前流程的中间状态或输出数据。
        self._repository = repository

    # 业务意图：委托 repository 持久化观测.
    async def persist(
        self,
        command: PersistQuotaObservationCommand,
    ) -> QuotaProjectionPersistenceResult:
        """委托 repository 持久化观测.

        Args:
            command: 持久化命令。

        Returns:
            持久化结果。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await self._repository.persist(command)


# 业务意图：SQLAlchemy 实现：观测幂等入库和窗口 LWW。
class SqlAlchemyQuotaProjectionRepository:
    """SQLAlchemy 实现：观测幂等入库和窗口 LWW。

    锁边界：对 observation 与每个 window 行 ``with_for_update`` 悲观锁，
    避免并发写丢失或幂等窗口下的冲突覆盖。
    """

    # 业务意图：绑定当前事务会话.
    def __init__(self, session: AsyncSession) -> None:
        """绑定当前事务会话."""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session

    # 业务意图：解析观测时点覆盖该账号的订阅计费周期。
    async def _current_reset_count_cycle_id(
        self,
        command: PersistQuotaObservationCommand,
        *,
        fetched_at: datetime,
        succeeded: bool,
    ) -> int | None:
        """解析观测时点覆盖该账号的订阅计费周期。"""
        # 调用 any 获取 has_weekly，供后续业务分支继续处理。
        has_weekly = any(resource.key.window_type.value == "weekly" for resource in command.result.resources)
        # 只有成功/部分成功、企业 scope 且包含 weekly 资源时才需要查询周期。
        if not succeeded or command.enterprise_id is None or not has_weekly:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            await self._session.execute(
                select(SubscriptionBillingCycle.id)
                .where(
                    SubscriptionBillingCycle.enterprise_id == command.enterprise_id,
                    SubscriptionBillingCycle.provider_account_id == command.result.account_id,
                    SubscriptionBillingCycle.period_start <= fetched_at,
                    SubscriptionBillingCycle.period_end > fetched_at,
                )
                .order_by(
                    SubscriptionBillingCycle.period_start.desc(),
                    SubscriptionBillingCycle.id.desc(),
                )
                .limit(1)
            )
        ).scalar_one_or_none()

    # 业务意图：持久化观测并更新资源投影.
    async def persist(
        self,
        command: PersistQuotaObservationCommand,
    ) -> QuotaProjectionPersistenceResult:
        """持久化观测并更新资源投影.

        生命周期：
        1) 按 (scope, account, raw_hash, fetched_at) 查/建观测记录（幂等）；
        2) 逐资源 LWW 更新 window；
        幂等键构成：scope_key + account_id + raw_hash + fetched_at。
        命中且证据一致：observation_replayed=True；证据变更：抛冲突。

        Args:
            command: 持久化命令。

        Returns:
            含 applied/replayed/stale 的结果。

        Raises:
            QuotaProjectionConflictError: 幂等冲突。
        """
        # 调用 _scope_parts 获取 (scope, scope_key)，供后续业务分支继续处理。
        scope, scope_key = _scope_parts(command.scope_key, command.enterprise_id)
        # 准备 result，作为当前流程的中间状态或输出数据。
        result = command.result
        # 调用 _evidence_payload 获取 payload，供后续业务分支继续处理。
        payload = _evidence_payload(result)
        # 调用 _evidence_hash 获取 raw_hash，供后续业务分支继续处理。
        raw_hash = _evidence_hash(result, payload)
        # 调用 _db_datetime 获取 fetched_at，供后续业务分支继续处理。
        fetched_at = _db_datetime(result.observed_at)
        # QuotaObservationResult 已保证 observed_at 带时区；此断言保护数据库时间转换的内部不变量。
        assert fetched_at is not None
        # 调用 scalar_one_or_none 获取 observation，供后续业务分支继续处理。
        observation = (
            await self._session.execute(
                select(AccountQuotaObservation)
                .where(
                    AccountQuotaObservation.scope_key == scope_key,
                    AccountQuotaObservation.account_id == result.account_id,
                    AccountQuotaObservation.raw_hash == raw_hash,
                    AccountQuotaObservation.fetched_at == fetched_at,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        # 准备 succeeded，作为当前流程的中间状态或输出数据。
        succeeded = result.status in {
            # 只有成功/部分成功结果能驱动窗口投影与可能重置计数，失败结果不刷新额度状态。
            QuotaObservationStatus.SUCCEEDED,
            QuotaObservationStatus.PARTIAL,
        }
        # 调用 _current_reset_count_cycle_id 获取 reset_count_cycle_id，供后续业务分支继续处理。
        reset_count_cycle_id = await self._current_reset_count_cycle_id(
            command,
            fetched_at=fetched_at,
            succeeded=succeeded,
        )
        # 准备 error_code，作为当前流程的中间状态或输出数据。
        error_code = result.failure.code if result.failure is not None else None
        # 调用 max 获取 latency_ms，供后续业务分支继续处理。
        latency_ms = max(0, int((result.completed_at - result.observed_at).total_seconds() * 1000))
        # 准备 replayed_observation，作为当前流程的中间状态或输出数据。
        replayed_observation = observation is not None
        # 未命中幂等键时创建不可变观测行，并在 flush 后获得 observation.id。
        if observation is None:
            # 调用 AccountQuotaObservation 获取 observation，供后续业务分支继续处理。
            observation = AccountQuotaObservation(
                # 首次见到该证据：新建不变观测记录
                enterprise_id=command.enterprise_id,
                scope=scope,
                scope_key=scope_key,
                account_id=result.account_id,
                source_code=result.source_code,
                fetched_at=fetched_at,
                source=command.source.value,
                raw_hash=raw_hash,
                payload_redacted=payload,
                success=succeeded,
                error_code=error_code,
                latency_ms=latency_ms,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            self._session.add(observation)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await self._session.flush()
        # 根据 observation.source_code != result.source_code or observation.source != command.so… 选择对应业务分支。
        elif (
            # 命中同一证据键时所有不变证据字段都必须一致，任一变化都不是合法重放。
            observation.source_code != result.source_code
            or observation.source != command.source.value
            or observation.payload_redacted != payload
            or observation.success != succeeded
            or observation.error_code != error_code
            or observation.latency_ms != latency_ms
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaProjectionConflictError("quota observation replay changed immutable evidence")

        # ----- 资源投影 LWW 循环 -----

        # 经 set 取得 applied，供 persist 后续步骤使用
        applied: set[QuotaResourceKey] = set()
        # 调用 set 获取 replayed，供后续业务分支继续处理。
        replayed: set[QuotaResourceKey] = set()
        # 调用 set 获取 stale，供后续业务分支继续处理。
        stale: set[QuotaResourceKey] = set()
        # 准备 versions，作为当前流程的中间状态或输出数据。
        versions: dict[QuotaResourceKey, int] = {}
        # 按稳定资源 key 遍历本次观测；每个资源行独立执行锁定和 observed_at 比较。
        for resource in sorted(result.resources, key=lambda item: item.key):
            # 准备 key，作为当前流程的中间状态或输出数据。
            key = resource.key
            # 调用 scalar_one_or_none 获取 row，供后续业务分支继续处理。
            row = (
                await self._session.execute(
                    select(AccountQuotaWindow)
                    .where(
                        AccountQuotaWindow.scope_key == scope_key,
                        AccountQuotaWindow.account_id == result.account_id,
                        AccountQuotaWindow.window_type == key.window_type.value,
                        AccountQuotaWindow.native_resource_code == key.native_resource_code,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()
            # 调用 _resource_values 获取 values，供后续业务分支继续处理。
            values = _resource_values(resource)
            # 没有历史窗口行时创建初始投影，并以无 previous 基线初始化可能重置计数。
            if row is None:
                # 调用 next_possible_reset_counter 获取 counter，供后续业务分支继续处理。
                counter = next_possible_reset_counter(
                    is_weekly=key.window_type.value == "weekly",
                    previous=None,
                    current=resource,
                    previous_state=None,
                    current_cycle_id=reset_count_cycle_id,
                )
                # 调用 AccountQuotaWindow 获取 row，供后续业务分支继续处理。
                row = AccountQuotaWindow(
                    enterprise_id=command.enterprise_id,
                    scope=scope,
                    scope_key=scope_key,
                    account_id=result.account_id,
                    observation_id=observation.id,
                    window_type=key.window_type.value,
                    native_resource_code=key.native_resource_code,
                    reset_count_cycle_id=counter.cycle_id,
                    current_cycle_reset_count=counter.count,
                    last_reset_marker=counter.last_marker,
                    **values,
                )
                # 调用 add 完成当前阶段的外部交互或状态处理。
                self._session.add(row)
                # 调用 flush 完成当前阶段的外部交互或状态处理。
                await self._session.flush()
                # 调用 add 完成当前阶段的外部交互或状态处理。
                applied.add(key)
                # 准备 versions[key]，作为当前流程的中间状态或输出数据。
                versions[key] = row.version
                # 新行已经完成本次资源应用，跳过后续旧行比较，进入下一个资源。
                continue

            # 已有观测时间晚于本次资源，说明当前输入过时，只记录 stale 而不覆盖新数据。
            if _utc(row.observed_at) > resource.observed_at:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                stale.add(key)
                # 准备 versions[key]，作为当前流程的中间状态或输出数据。
                versions[key] = row.version
                # 过时资源不应进入计数或字段更新，继续处理下一个资源。
                continue
            # 比较所有可写字段，供同一 observed_at 的幂等重放分支复用。
            same_values = all(getattr(row, field_name) == value for field_name, value in values.items())
            # 同一 observed_at 表示同一时间点证据：完全一致是 replay，任何字段不同都是冲突。
            if _utc(row.observed_at) == resource.observed_at:
                # 同时间但值不同不能用 LWW 覆盖，因为它表示同一证据键出现了不可解释的变化。
                if not same_values:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise QuotaProjectionConflictError(
                        f"{key.window_type.value}:{key.native_resource_code} changed at the same observed_at"
                    )
                # 调用 add 完成当前阶段的外部交互或状态处理。
                replayed.add(key)
                # 准备 versions[key]，作为当前流程的中间状态或输出数据。
                versions[key] = row.version
                # 一致的同时间资源无需递增 version，继续处理剩余资源。
                continue

            # 当前 observed_at 更新时，先基于旧窗口和订阅周期计算可能重置计数。
            counter = next_possible_reset_counter(
                is_weekly=key.window_type.value == "weekly",
                previous=row,
                current=resource,
                previous_state=_reset_counter_state(row),
                current_cycle_id=reset_count_cycle_id,
            )
            # 准备 row.observation_id，作为当前流程的中间状态或输出数据。
            row.observation_id = observation.id
            # 调用 _apply_reset_counter_state 完成当前阶段的外部交互或状态处理。
            _apply_reset_counter_state(row, counter)
            # 将本次快照字段逐项写入已锁定的旧行，再递增 version 标记一次 LWW 应用。
            for field_name, value in values.items():
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                setattr(row, field_name, value)
            # 准备 row.version，作为当前流程的中间状态或输出数据。
            row.version += 1
            # 调用 add 完成当前阶段的外部交互或状态处理。
            applied.add(key)
            # 准备 versions[key]，作为当前流程的中间状态或输出数据。
            versions[key] = row.version

        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await self._session.flush()
        # 所有资源修改统一 flush 到调用方事务；本方法不负责 commit/rollback。
        return QuotaProjectionPersistenceResult(
            observation_id=observation.id,
            observation_replayed=replayed_observation,
            applied_resources=frozenset(applied),
            replayed_resources=frozenset(replayed),
            stale_resources=frozenset(stale),
            resource_versions=versions,
        )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccountQuotaProjectionService",
    "PersistQuotaObservationCommand",
    "QuotaProjectionConflictError",
    "QuotaProjectionPersistenceResult",
    "QuotaProjectionRepository",
    "SqlAlchemyQuotaProjectionRepository",
]
