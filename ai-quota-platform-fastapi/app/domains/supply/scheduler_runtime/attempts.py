"""Pre-dispatch supply orchestration with provider-cap and window liability."""

# 模块说明：实现 attempts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 attempts 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass, replace 依赖，使 attempts 使用标准接口完成其职责
from dataclasses import dataclass, replace

# 装配 datetime, timedelta 依赖，使 attempts 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Decimal 依赖，使 attempts 使用标准接口完成其职责
from decimal import Decimal

# 装配 Enum, StrEnum 依赖，使 attempts 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 hashlib 依赖，使 attempts 使用标准接口完成其职责
import hashlib

# 装配 Any, Protocol 依赖，使 attempts 使用标准接口完成其职责
from typing import Any, Protocol

# 复用共享边界 app.domains.supply.provider_caps，避免在本模块复制其规则
from app.domains.supply.provider_caps import (
    ProviderCapReservation,
    ReserveProviderCapCommand,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseCapacityError,
    AccountLeaseGrant,
    AcquireAccountLeaseCommand,
    CandidateDecision,
    ConfirmWindowsCommand,
    NoSchedulableAccountError,
    ReleaseWindowsCommand,
    ReservationBundle,
    ReserveWindowsCommand,
    SchedulingRequest,
    SchedulingResult,
    WindowType,
    positive_id,
    request_id,
    utc_datetime,
)


# 业务意图：为请求返回候选账户和可选账户的调度契约。
class SupplySchedulerPort(Protocol):
    """为请求返回候选账户和可选账户的调度契约。"""

    # 业务意图：执行资格过滤、评分和回退池选择。
    async def schedule(self, request: SchedulingRequest) -> SchedulingResult:
        """执行资格过滤、评分和回退池选择。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：管理账户并发租约的取得、续期和释放。
class AccountLeasePort(Protocol):
    """管理账户并发租约的取得、续期和释放。"""

    # 业务意图：取得跨进程槽位并写入账户租约审计记录。
    async def acquire(self, command: AcquireAccountLeaseCommand) -> AccountLeaseGrant:
        """取得跨进程槽位并写入账户租约审计记录。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：校验版本后顺延租约并返回新 grant。
    async def heartbeat(self, grant: AccountLeaseGrant, *, now: datetime, expires_at: datetime) -> AccountLeaseGrant:
        """校验版本后顺延租约并返回新 grant。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：释放槽位并推进租约审计状态。
    async def release(self, grant: AccountLeaseGrant, *, now: datetime) -> AccountLeaseGrant:
        """释放槽位并推进租约审计状态。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：管理尝试关联的窗口额度责任。
class WindowReservationPort(Protocol):
    """管理尝试关联的窗口额度责任。"""

    # 业务意图：幂等创建窗口预留。
    async def reserve(self, command: ReserveWindowsCommand) -> ReservationBundle:
        """幂等创建窗口预留。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按版本围栏确认实际窗口用量。
    async def confirm(self, command: ConfirmWindowsCommand) -> ReservationBundle:
        """按版本围栏确认实际窗口用量。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按版本围栏释放未结算窗口预留。
    async def release(self, command: ReleaseWindowsCommand) -> ReservationBundle:
        """按版本围栏释放未结算窗口预留。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：管理供应商级并发/额度上限的预留责任。
class ProviderCapPort(Protocol):
    """管理供应商级并发/额度上限的预留责任。"""

    # 业务意图：预留供应商级容量。
    async def reserve(self, command: ReserveProviderCapCommand) -> ProviderCapReservation:
        """预留供应商级容量。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按确认的 QUOTA-EQ 结算供应商容量预留。
    async def settle(self, reservation_id: int, confirmed_quota_eq: Decimal) -> ProviderCapReservation:
        """按确认的 QUOTA-EQ 结算供应商容量预留。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：释放尚未结算的供应商容量预留。
    async def release(self, reservation_id: int) -> ProviderCapReservation:
        """释放尚未结算的供应商容量预留。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：把供应商账户、租约、窗口预留和供应商容量预留绑定到一次尝试。
@dataclass(frozen=True)
class SupplyAttemptBinding:
    """把供应商账户、租约、窗口预留和供应商容量预留绑定到一次尝试。"""

    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 supply_scope_key，作为当前流程的中间状态或输出数据。
    supply_scope_key: str
    # 准备 account_lease_id，作为当前流程的中间状态或输出数据。
    account_lease_id: str
    # 准备 availability_mode，作为当前流程的中间状态或输出数据。
    availability_mode: str
    # 准备 window_reservation_ids，作为当前流程的中间状态或输出数据。
    window_reservation_ids: tuple[int, ...]
    # 准备 provider_cap_reservation_id，作为当前流程的中间状态或输出数据。
    provider_cap_reservation_id: int | None


# 业务意图：向核算层登记一次已取得资源的上游尝试及其计价上下文。
@dataclass(frozen=True)
class AttemptStartCommand:
    """向核算层登记一次已取得资源的上游尝试及其计价上下文。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 binding，作为当前流程的中间状态或输出数据。
    binding: SupplyAttemptBinding
    # 准备 requested_model，作为当前流程的中间状态或输出数据。
    requested_model: str
    # 准备 served_model，作为当前流程的中间状态或输出数据。
    served_model: str
    # 准备 started_at，作为当前流程的中间状态或输出数据。
    started_at: datetime
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    collection_version: int | None = None
    # 保存 target_pool_id 的阶段状态，供 attempts 后续判断与输出复用
    target_pool_id: int | None = None
    # 保存 route_target_id 的阶段状态，供 attempts 后续判断与输出复用
    route_target_id: int | None = None
    # 保存 account_model_binding_id 的阶段状态，供 attempts 后续判断与输出复用
    account_model_binding_id: int | None = None
    # 保存 collection_source_id 的阶段状态，供 attempts 后续判断与输出复用
    collection_source_id: int | None = None
    # 保存 remote_model_id 的阶段状态，供 attempts 后续判断与输出复用
    remote_model_id: str | None = None
    # 保存 provider_model_id 的阶段状态，供 attempts 后续判断与输出复用
    provider_model_id: int | None = None
    # 准备 served_collection_id，作为当前流程的中间状态或输出数据。
    served_collection_id: int | None = None
    # 准备 valuation_model_id，作为当前流程的中间状态或输出数据。
    valuation_model_id: int | None = None
    # 准备 outbound_payload_hash，作为当前流程的中间状态或输出数据。
    outbound_payload_hash: str | None = None
    # 准备 upstream_idempotency_key，作为当前流程的中间状态或输出数据。
    upstream_idempotency_key: str | None = None
    # 准备 cost_version_id_at_dispatch，作为当前流程的中间状态或输出数据。
    cost_version_id_at_dispatch: int | None = None
    # 准备 cost_resolution_status，作为当前流程的中间状态或输出数据。
    cost_resolution_status: str = "pending"


# 业务意图：提供尝试落账入口；返回记录和是否为幂等重放。
class AccountingAttemptPort(Protocol):
    """提供尝试落账入口；返回记录和是否为幂等重放。"""

    # 业务意图：登记资源绑定和上游请求的起始状态。
    async def start_attempt(self, command: AttemptStartCommand) -> tuple[Any, bool]:
        """登记资源绑定和上游请求的起始状态。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：编排一次供应尝试所需的请求、策略版本和计价/容量信息。
@dataclass(frozen=True)
class AcquireSupplyAttemptCommand:
    """编排一次供应尝试所需的请求、策略版本和计价/容量信息。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 scheduling_request，作为当前流程的中间状态或输出数据。
    scheduling_request: SchedulingRequest
    # 准备 served_model，作为当前流程的中间状态或输出数据。
    served_model: str
    # 准备 expected_policy_versions，作为当前流程的中间状态或输出数据。
    expected_policy_versions: Mapping[WindowType, int]
    # 准备 provider_cap_command，作为当前流程的中间状态或输出数据。
    provider_cap_command: ReserveProviderCapCommand
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    collection_version: int | None = None
    # 保存 target_pool_id 的阶段状态，供 attempts 后续判断与输出复用
    target_pool_id: int | None = None
    # 保存 route_target_id 的阶段状态，供 attempts 后续判断与输出复用
    route_target_id: int | None = None
    # 保存 account_model_binding_id 的阶段状态，供 attempts 后续判断与输出复用
    account_model_binding_id: int | None = None
    # 保存 collection_source_id 的阶段状态，供 attempts 后续判断与输出复用
    collection_source_id: int | None = None
    # 保存 remote_model_id 的阶段状态，供 attempts 后续判断与输出复用
    remote_model_id: str | None = None
    # 保存 provider_model_id 的阶段状态，供 attempts 后续判断与输出复用
    provider_model_id: int | None = None
    # 准备 served_collection_id，作为当前流程的中间状态或输出数据。
    served_collection_id: int | None = None
    # 准备 valuation_model_id，作为当前流程的中间状态或输出数据。
    valuation_model_id: int | None = None
    # 准备 outbound_payload_hash，作为当前流程的中间状态或输出数据。
    outbound_payload_hash: str | None = None
    # 准备 upstream_idempotency_key，作为当前流程的中间状态或输出数据。
    upstream_idempotency_key: str | None = None
    # 准备 cost_version_id_at_dispatch，作为当前流程的中间状态或输出数据。
    cost_version_id_at_dispatch: int | None = None
    # 准备 cost_resolution_status，作为当前流程的中间状态或输出数据。
    cost_resolution_status: str = "pending"

    # 业务意图：校验企业、请求、供应商容量命令之间的身份一致性。
    def __post_init__(self) -> None:
        """校验企业、请求、供应商容量命令之间的身份一致性。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.enterprise_id, "enterprise_id")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.attempt_no, "attempt_no")
        # served_model 不能为空且受数据库字段长度限制，避免写入无效尝试。
        if not self.served_model or len(self.served_model) > 255:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("served_model is invalid")
        # 根据 self.scheduling_request.enterprise_id != self.enterprise_id 选择对应业务分支。
        if self.scheduling_request.enterprise_id != self.enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("scheduling request enterprise does not match attempt")
        # 根据 self.scheduling_request.scope_key not in {'system', f'enterprise:{self.enterprise… 选择对应业务分支。
        if self.scheduling_request.scope_key not in {"system", f"enterprise:{self.enterprise_id}"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("scheduling scope does not match enterprise")
        # 根据 self.provider_cap_command.enterprise_id != self.enterprise_id 选择对应业务分支。
        if self.provider_cap_command.enterprise_id != self.enterprise_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("provider cap enterprise does not match attempt")
        # 根据 self.provider_cap_command.request_id != self.request_id or self.provider_cap_comm… 选择对应业务分支。
        if (
            # 供应商容量预留必须属于同一请求和尝试，防止清理时释放错误责任。
            self.provider_cap_command.request_id != self.request_id
            or self.provider_cap_command.attempt_no != self.attempt_no
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("provider cap identity does not match attempt")

    # 业务意图：返回补齐本次请求和尝试 ID 的调度请求副本。
    @property
    def bound_request(self) -> SchedulingRequest:
        """返回补齐本次请求和尝试 ID 的调度请求副本。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return replace(self.scheduling_request, request_id=self.request_id, attempt_no=self.attempt_no)


# 业务意图：记录资源清理步骤失败的稳定代码和截断后的摘要。
@dataclass(frozen=True)
class CleanupIssue:
    """记录资源清理步骤失败的稳定代码和截断后的摘要。"""

    # 准备 step，作为当前流程的中间状态或输出数据。
    step: str
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 summary，作为当前流程的中间状态或输出数据。
    summary: str

    # 业务意图：从异常提取清理步骤、错误码和有限长度摘要。
    @classmethod
    def from_error(cls, step: str, error: BaseException) -> CleanupIssue:
        """从异常提取清理步骤、错误码和有限长度摘要。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            step, str(getattr(error, "code", type(error).__name__))[:128], (str(error) or type(error).__name__)[:512]
        )


# 业务意图：读取异常上已附加且格式正确的清理问题集合。
def cleanup_issues_from(error: BaseException) -> tuple[CleanupIssue, ...]:
    """读取异常上已附加且格式正确的清理问题集合。"""

    # 调用 getattr 获取 value，供后续业务分支继续处理。
    value = getattr(error, "cleanup_issues", ())
    # 只有完整的 CleanupIssue 元组才作为观测数据返回，其他属性视为无效。
    return value if isinstance(value, tuple) and all(isinstance(item, CleanupIssue) for item in value) else ()


# 业务意图：候选账户均因取得阶段容量竞争失败，无法建立供应尝试。
class SupplyAttemptCapacityError(RuntimeError):
    """候选账户均因取得阶段容量竞争失败，无法建立供应尝试。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "supply_attempt_capacity_exhausted"

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, result: SchedulingResult, attempted_account_ids: tuple[int, ...]) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.code)
        # 准备 self.scheduling_result，作为当前流程的中间状态或输出数据。
        self.scheduling_result = result
        # 准备 self.attempted_account_ids，作为当前流程的中间状态或输出数据。
        self.attempted_account_ids = attempted_account_ids


# 业务意图：一次已完成资源占用和核算登记、可继续转发请求的供应尝试。
@dataclass(frozen=True)
class SupplyAttempt:
    """一次已完成资源占用和核算登记、可继续转发请求的供应尝试。"""

    # 准备 command，作为当前流程的中间状态或输出数据。
    command: AcquireSupplyAttemptCommand
    # 准备 scheduling_result，作为当前流程的中间状态或输出数据。
    scheduling_result: SchedulingResult
    # 准备 decision，作为当前流程的中间状态或输出数据。
    decision: CandidateDecision
    # 准备 lease_grant，作为当前流程的中间状态或输出数据。
    lease_grant: AccountLeaseGrant
    # 准备 provider_cap_reservation，作为当前流程的中间状态或输出数据。
    provider_cap_reservation: ProviderCapReservation | None
    # 准备 reservation_bundle，作为当前流程的中间状态或输出数据。
    reservation_bundle: ReservationBundle
    # 准备 binding，作为当前流程的中间状态或输出数据。
    binding: SupplyAttemptBinding
    # 准备 accounting_attempt，作为当前流程的中间状态或输出数据。
    accounting_attempt: Any
    # 准备 accounting_replayed，作为当前流程的中间状态或输出数据。
    accounting_replayed: bool

    # 业务意图：返回尝试所属请求 ID。
    @property
    def request_id(self) -> str:
        """返回尝试所属请求 ID。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.command.request_id

    # 业务意图：返回请求内的尝试序号。
    @property
    def attempt_no(self) -> int:
        """返回请求内的尝试序号。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.command.attempt_no


# 业务意图：供应尝试结束时窗口责任的三种处理结果。
class ReservationDisposition(StrEnum):
    """供应尝试结束时窗口责任的三种处理结果。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 attempts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 CONFIRMED，作为当前流程的中间状态或输出数据。
    CONFIRMED = "confirmed"
    # 准备 RELEASED，作为当前流程的中间状态或输出数据。
    RELEASED = "released"
    # 准备 RETAINED_FOR_RECONCILIATION，作为当前流程的中间状态或输出数据。
    RETAINED_FOR_RECONCILIATION = "retained_for_reconciliation"


# 业务意图：供应尝试收尾后的资源状态、责任处理方式和清理问题。
@dataclass(frozen=True)
class SupplyAttemptCompletion:
    """供应尝试收尾后的资源状态、责任处理方式和清理问题。"""

    # 准备 attempt，作为当前流程的中间状态或输出数据。
    attempt: SupplyAttempt
    # 准备 reservation_disposition，作为当前流程的中间状态或输出数据。
    reservation_disposition: ReservationDisposition
    # 准备 reservation_bundle，作为当前流程的中间状态或输出数据。
    reservation_bundle: ReservationBundle
    # 准备 provider_cap_reservation，作为当前流程的中间状态或输出数据。
    provider_cap_reservation: ProviderCapReservation | None
    # 准备 lease_grant，作为当前流程的中间状态或输出数据。
    lease_grant: AccountLeaseGrant
    # 准备 cleanup_issues，作为当前流程的中间状态或输出数据。
    cleanup_issues: tuple[CleanupIssue, ...] = ()


# 业务意图：按固定顺序取得、心跳、结算或释放供应尝试资源。
class SupplyOrchestrator:
    """按固定顺序取得、心跳、结算或释放供应尝试资源。"""

    # 业务意图：保存各领域端口和租约/窗口预留 TTL 配置。
    def __init__(
        self,
        scheduler: SupplySchedulerPort,
        lease_manager: AccountLeasePort,
        window_reservations: WindowReservationPort,
        accounting: AccountingAttemptPort,
        *,
        provider_caps: ProviderCapPort | None = None,
        # 租约 TTL（默认 2 分钟）：租约持有者必须在此间隔内完成一次心跳
        # （heartbeat_attempt），否则槽位过期、并发容量被回收。取值依据：
        # 显著大于最慢的上游调用耗时（留足心跳余量），同时足够短，使崩溃
        # 请求占用的槽位能快速释放。
        lease_ttl: timedelta = timedelta(minutes=2),
        # 窗口预留 TTL（默认 2 分钟）：预留必须在此时间内确认结算或主动释放，
        # 否则由窗口预留的超时回收把额度责任归还。取值依据同上，与租约 TTL
        # 保持一致，保证“租约与预留同时失效、无需错位清理”。
        reservation_ttl: timedelta = timedelta(minutes=2),
    ) -> None:
        """保存各领域端口和租约/窗口预留 TTL 配置。"""

        # 准备 self._scheduler，作为当前流程的中间状态或输出数据。
        self._scheduler = scheduler
        # 准备 self._lease_manager，作为当前流程的中间状态或输出数据。
        self._lease_manager = lease_manager
        # 准备 self._window_reservations，作为当前流程的中间状态或输出数据。
        self._window_reservations = window_reservations
        # 准备 self._accounting，作为当前流程的中间状态或输出数据。
        self._accounting = accounting
        # 准备 self._provider_caps，作为当前流程的中间状态或输出数据。
        self._provider_caps = provider_caps
        # 准备 self._lease_ttl，作为当前流程的中间状态或输出数据。
        self._lease_ttl = lease_ttl
        # 准备 self._reservation_ttl，作为当前流程的中间状态或输出数据。
        self._reservation_ttl = reservation_ttl

    # 业务意图：按候选评分顺序占用容量、窗口、租约并登记核算尝试。
    async def acquire_attempt(self, command: AcquireSupplyAttemptCommand) -> SupplyAttempt:
        """按候选评分顺序占用容量、窗口、租约并登记核算尝试。"""

        # 按总得分降序逐个尝试候选账户：每个候选依次
        # 预留 provider cap -> 预留窗口额度 -> 获取账户并发租约 -> 落账。
        # 顺序原则：先占用可逆性最弱/最外层的责任，逐级深入；任一环节失败，
        # 回滚此前全部已占资源（_cleanup）后换下一个候选。
        request = command.bound_request
        # 调用 schedule 获取 result，供后续业务分支继续处理。
        result = await self._scheduler.schedule(request)
        # 调度没有选出账户时不进入资源占用阶段，直接把完整结果交给调用方。
        if result.selected_account_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise NoSchedulableAccountError(result)
        # 调用 sorted 获取 decisions，供后续业务分支继续处理。
        decisions = sorted(
            (item for item in result.decisions if item.eligible and item.score is not None),
            key=lambda item: (-item.score.total if item.score is not None else 0, item.account_id),
        )
        # 准备 attempted，作为当前流程的中间状态或输出数据。
        attempted: list[int] = []
        # 每个候选独立清理；容量竞争失败可以继续尝试后续候选。
        for decision in decisions:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            attempted.append(decision.account_id)
            # 准备 cap，作为当前流程的中间状态或输出数据。
            cap: ProviderCapReservation | None = None
            # 准备 windows，作为当前流程的中间状态或输出数据。
            windows: ReservationBundle | None = None
            # 准备 lease，作为当前流程的中间状态或输出数据。
            lease: AccountLeaseGrant | None = None
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # provider cap 是本编排链的必需端口，缺失时不能假装只依赖窗口/租约。
                if self._provider_caps is None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise RuntimeError("provider cap service is required")
                # 根据 command.provider_cap_command.provider_id != decision.provider_id 选择对应业务分支。
                if command.provider_cap_command.provider_id != decision.provider_id:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ValueError("selected provider differs from provider cap command")
                # 调用 reserve 获取 cap，供后续业务分支继续处理。
                cap = await self._provider_caps.reserve(command.provider_cap_command)
                # 先建立供应商级责任，再为当前账户的请求窗口建立预留。
                windows = await self._window_reservations.reserve(
                    ReserveWindowsCommand(
                        enterprise_id=None if request.scope_key == "system" else command.enterprise_id,
                        scope_key=request.scope_key,
                        account_id=decision.account_id,
                        request_id=command.request_id,
                        attempt_no=command.attempt_no,
                        estimated_quota_eq={item: request.estimated_quota_eq for item in request.required_windows},
                        now=request.now,
                        expires_at=request.now + self._reservation_ttl,
                        expected_policy_versions=command.expected_policy_versions,
                    )
                )
                # 窗口预留成功后再占账户并发槽位，取得的 lease 绑定到本候选账户。
                lease = await self._lease_manager.acquire(
                    AcquireAccountLeaseCommand(
                        enterprise_id=(None if request.scope_key == "system" else command.enterprise_id),
                        scope_key=request.scope_key,
                        account_id=decision.account_id,
                        request_id=command.request_id,
                        attempt_no=command.attempt_no,
                        lease_id=_lease_id(
                            request.scope_key,
                            command.request_id,
                            command.attempt_no,
                            decision.account_id,
                        ),
                        max_concurrency=decision.max_concurrency,
                        now=request.now,
                        expires_at=request.now + self._lease_ttl,
                    )
                )
                # 资源都取得后生成绑定，核算层以它关联后续上游尝试和收尾。
                binding = SupplyAttemptBinding(
                    provider_id=decision.provider_id,
                    provider_account_id=decision.account_id,
                    supply_scope_key=request.scope_key,
                    account_lease_id=lease.record.lease_id,
                    availability_mode=decision.availability_mode,
                    window_reservation_ids=tuple(item.id for item in windows.reservations),
                    provider_cap_reservation_id=cap.id if cap else None,
                )
                # 核算登记返回 replayed 时沿用已存在的尝试，但当前资源绑定仍继续返回。
                accounting_attempt, replayed = await self._accounting.start_attempt(
                    AttemptStartCommand(
                        enterprise_id=command.enterprise_id,
                        request_id=command.request_id,
                        attempt_no=command.attempt_no,
                        binding=binding,
                        requested_model=request.requested_model,
                        served_model=command.served_model,
                        started_at=request.now,
                        provider_model_id=command.provider_model_id,
                        collection_version=command.collection_version,
                        target_pool_id=command.target_pool_id,
                        route_target_id=command.route_target_id,
                        account_model_binding_id=command.account_model_binding_id,
                        collection_source_id=command.collection_source_id,
                        remote_model_id=command.remote_model_id,
                        served_collection_id=command.served_collection_id,
                        valuation_model_id=command.valuation_model_id,
                        outbound_payload_hash=command.outbound_payload_hash,
                        upstream_idempotency_key=command.upstream_idempotency_key,
                        cost_version_id_at_dispatch=command.cost_version_id_at_dispatch,
                        cost_resolution_status=command.cost_resolution_status,
                    )
                )
                # 四类资源全部准备好，返回给网关层开始实际上游调用。
                return SupplyAttempt(
                    command, result, decision, lease, cap, windows, binding, accounting_attempt, replayed
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except AccountLeaseCapacityError as error:
                # 并发容量竞争失败（非故障）：这是调度时与真实获取之间的
                # 竞态窗口，通常意味着其它进程刚占满了该账户的槽位——
                # 清理本候选已占资源后换下一个候选重试。
                issues = await self._cleanup(
                    request,
                    lease,
                    windows,
                    cap,
                    request_id=command.request_id,
                    attempt_no=command.attempt_no,
                )
                # 清理成功才允许继续下一个候选；任何清理问题都让主异常向外传播。
                if issues:
                    # 调用 _attach_cleanup_issues 完成当前阶段的外部交互或状态处理。
                    _attach_cleanup_issues(error, issues)
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise
                # 当前账户只是在真实取得时发生容量竞态，切换到下一个已排序候选。
                continue
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException as error:
                # 其它任何失败：同样回滚已占资源；回滚过程中的失败以
                # CleanupIssue 挂在原异常上透出（用于观测），不掩盖主错误。
                issues = await self._cleanup(
                    request,
                    lease,
                    windows,
                    cap,
                    request_id=command.request_id,
                    attempt_no=command.attempt_no,
                )
                # 调用 _attach_cleanup_issues 完成当前阶段的外部交互或状态处理。
                _attach_cleanup_issues(error, issues)
                # 主异常保持原类型传播，清理失败通过附加观测字段传出。
                raise
        # 所有已评分候选都尝试过仍未取得资源，返回尝试过的账户供调用方诊断。
        raise SupplyAttemptCapacityError(result, tuple(attempted))

    # 业务意图：续期供应尝试的账户租约，并用新 grant 返回不可变尝试副本。
    async def heartbeat_attempt(self, attempt: SupplyAttempt, *, now: datetime) -> SupplyAttempt:
        """续期供应尝试的账户租约，并用新 grant 返回不可变尝试副本。"""

        # 调用 utc_datetime 获取 now，供后续业务分支继续处理。
        now = utc_datetime(now, "now")
        # 调用 heartbeat 获取 lease，供后续业务分支继续处理。
        lease = await self._lease_manager.heartbeat(attempt.lease_grant, now=now, expires_at=now + self._lease_ttl)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return replace(attempt, lease_grant=lease)

    # 业务意图：确认窗口和供应商容量用量，随后释放账户租约。
    async def settle_attempt(
        self,
        attempt: SupplyAttempt,
        *,
        confirmed_quota_eq: Decimal,
        now: datetime,
        settlement_quality: str = "exact",
    ) -> SupplyAttemptCompletion:
        """确认窗口和供应商容量用量，随后释放账户租约。"""

        # 成功结算（disposition = confirmed）：窗口预留确认真实用量（reserved ->
        # settled），provider cap 结算，最后释放租约（active -> released）。
        now = utc_datetime(now, "now")
        # 准备 windows，作为当前流程的中间状态或输出数据。
        windows = attempt.reservation_bundle
        # 没有窗口预留时跳过确认；通常对应不需要窗口责任的资源模式。
        if windows.reservations:
            # 调用 confirm 获取 windows，供后续业务分支继续处理。
            windows = await self._window_reservations.confirm(
                ConfirmWindowsCommand(
                    scope_key=attempt.command.scheduling_request.scope_key,
                    request_id=attempt.request_id,
                    attempt_no=attempt.attempt_no,
                    confirmed_quota_eq={item.window_type: confirmed_quota_eq for item in windows.reservations},
                    reservation_fences=windows.fences,
                    now=now,
                    settlement_quality=settlement_quality,
                )
            )
        # 准备 cap，作为当前流程的中间状态或输出数据。
        cap = attempt.provider_cap_reservation
        # 没有供应商容量预留时不调用 settle；有预留时必须有服务和数据库 ID。
        if cap is not None:
            # 根据 self._provider_caps is None 选择对应业务分支。
            if self._provider_caps is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("provider cap service is required")
            # 准备 cap_id，作为当前流程的中间状态或输出数据。
            cap_id = cap.id
            # 缺少 ID 无法定位供应商责任，不能发送模糊的结算请求。
            if cap_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("provider_cap_reservation_id_missing")
            # 调用 settle 获取 cap，供后续业务分支继续处理。
            cap = await self._provider_caps.settle(cap_id, confirmed_quota_eq)
        # 调用 release 获取 lease，供后续业务分支继续处理。
        lease = await self._lease_manager.release(attempt.lease_grant, now=now)
        # 窗口/容量确认和租约释放成功后返回 confirmed 终态；提交由各下游负责。
        return SupplyAttemptCompletion(attempt, ReservationDisposition.CONFIRMED, windows, cap, lease)

    # 业务意图：释放未结算的窗口、供应商容量和账户租约。
    async def release_attempt(self, attempt: SupplyAttempt, *, now: datetime) -> SupplyAttemptCompletion:
        """释放未结算的窗口、供应商容量和账户租约。"""

        # 主动放弃（disposition = released）：窗口预留释放（reserved -> released，
        # 已过期则转 expired），provider cap 释放，最后释放租约。
        now = utc_datetime(now, "now")
        # 准备 windows，作为当前流程的中间状态或输出数据。
        windows = attempt.reservation_bundle
        # 有窗口责任才发送释放命令，空 bundle 不产生空释放调用。
        if windows.reservations:
            # 调用 release 获取 windows，供后续业务分支继续处理。
            windows = await self._window_reservations.release(
                ReleaseWindowsCommand(
                    scope_key=attempt.command.scheduling_request.scope_key,
                    request_id=attempt.request_id,
                    attempt_no=attempt.attempt_no,
                    reservation_fences=windows.fences,
                    now=now,
                )
            )
        # 准备 cap，作为当前流程的中间状态或输出数据。
        cap = attempt.provider_cap_reservation
        # 有容量责任时释放它；缺少服务或 ID 都是编排配置/数据错误。
        if cap is not None:
            # 根据 self._provider_caps is None 选择对应业务分支。
            if self._provider_caps is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("provider cap service is required")
            # 准备 cap_id，作为当前流程的中间状态或输出数据。
            cap_id = cap.id
            # 根据 cap_id is None 选择对应业务分支。
            if cap_id is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError("provider_cap_reservation_id_missing")
            # 调用 release 获取 cap，供后续业务分支继续处理。
            cap = await self._provider_caps.release(cap_id)
        # 调用 release 获取 lease，供后续业务分支继续处理。
        lease = await self._lease_manager.release(attempt.lease_grant, now=now)
        # 所有主动释放步骤完成后，返回 released 终态。
        return SupplyAttemptCompletion(attempt, ReservationDisposition.RELEASED, windows, cap, lease)

    # 业务意图：用量未知时只释放账户租约，保留窗口和供应商容量责任待对账。
    async def defer_attempt_for_reconciliation(
        self, attempt: SupplyAttempt, *, now: datetime
    ) -> SupplyAttemptCompletion:
        """用量未知时只释放账户租约，保留窗口和供应商容量责任待对账。

        中文说明：用量未知（待对账）时只释放并发租约（active -> released），
        窗口预留与 provider cap 责任保留（reserved 状态延续），待对账确认后再
        走 settle_attempt 落账。
        """

        # 上游结果未知不能把责任当作已释放；仅归还并发槽位，保留待结算数据。
        lease = await self._lease_manager.release(attempt.lease_grant, now=utc_datetime(now, "now"))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SupplyAttemptCompletion(
            attempt,
            ReservationDisposition.RETAINED_FOR_RECONCILIATION,
            attempt.reservation_bundle,
            attempt.provider_cap_reservation,
            lease,
        )

    # 业务意图：按逆序尽力清理候选已占资源，并收集每个失败步骤。
    async def _cleanup(
        self,
        request: SchedulingRequest,
        lease: AccountLeaseGrant | None,
        windows: ReservationBundle | None,
        cap: ProviderCapReservation | None,
        *,
        request_id: str,
        attempt_no: int,
    ) -> tuple[CleanupIssue, ...]:
        """按逆序尽力清理候选已占资源，并收集每个失败步骤。"""

        # 失败回滚：逆序释放已占资源（窗口 -> provider cap -> 租约）。
        # 全部为尽力而为：单项释放失败仅记录 CleanupIssue，不中断整体回滚；
        # 遗留的租约/预留最终由各自 TTL 过期回收兜底。
        issues: list[CleanupIssue] = []
        # 先释放窗口责任，失败只记录并继续清理后续资源。
        if windows is not None and windows.reservations:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 release 完成当前阶段的外部交互或状态处理。
                await self._window_reservations.release(
                    ReleaseWindowsCommand(
                        scope_key=request.scope_key,
                        request_id=request_id,
                        attempt_no=attempt_no,
                        reservation_fences=windows.fences,
                        now=request.now,
                    )
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException as error:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                issues.append(CleanupIssue.from_error("window_release", error))
        # provider cap 可能为空；有服务时即使 cap.id 缺失也记录为清理问题。
        if cap is not None and self._provider_caps is not None:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 准备 cap_id，作为当前流程的中间状态或输出数据。
                cap_id = cap.id
                # 根据 cap_id is None 选择对应业务分支。
                if cap_id is None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise RuntimeError("provider_cap_reservation_id_missing")
                # 调用 release 完成当前阶段的外部交互或状态处理。
                await self._provider_caps.release(cap_id)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException as error:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                issues.append(CleanupIssue.from_error("provider_cap_release", error))
        # 最后释放账户租约；前面清理失败也不能跳过并发槽位回收。
        if lease is not None:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 release 完成当前阶段的外部交互或状态处理。
                await self._lease_manager.release(lease, now=request.now)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException as error:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                issues.append(CleanupIssue.from_error("lease_release", error))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(issues)


# 业务意图：根据作用域、请求、尝试和账户生成稳定且不含明文业务值的 lease ID。
def _lease_id(scope_key: str, request: str, attempt_no: int, account_id: int) -> str:
    """根据作用域、请求、尝试和账户生成稳定且不含明文业务值的 lease ID。"""

    # 调用 hexdigest 获取 digest，供后续业务分支继续处理。
    digest = hashlib.sha256(f"{scope_key}\0{request}\0{attempt_no}\0{account_id}".encode()).hexdigest()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"lease-{digest[:58]}"


# 业务意图：尽力把本次清理问题追加到原异常，失败时保留原异常不变。
def _attach_cleanup_issues(error: BaseException, issues: tuple[CleanupIssue, ...]) -> None:
    """尽力把本次清理问题追加到原异常，失败时保留原异常不变。"""

    # 没有清理问题时不修改异常对象，避免无意义地添加动态属性。
    if not issues:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 准备 typed_error，作为当前流程的中间状态或输出数据。
        typed_error: Any = error
        # 异常对象可变时保留历史问题并追加本次问题，便于观测完整清理链。
        typed_error.cleanup_issues = (*cleanup_issues_from(error), *issues)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (AttributeError, TypeError):
        # 某些异常对象不可写属性；此时只能放弃附加信息，不能覆盖主错误。
        return


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AcquireSupplyAttemptCommand",
    "AttemptStartCommand",
    "CleanupIssue",
    "ReservationDisposition",
    "SupplyAttempt",
    "SupplyAttemptBinding",
    "SupplyAttemptCapacityError",
    "SupplyAttemptCompletion",
    "SupplyOrchestrator",
    "cleanup_issues_from",
]
