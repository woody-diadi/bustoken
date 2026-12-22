"""Durable gateway state machine and recovery orchestration.

The database and an upstream network can never share one atomic transaction.
This module therefore makes the boundary explicit:

* admission and every retry authorization are committed before supply work;
* a prepared attempt owns quota/cap/window/lease resources but is still safe to
  cancel;
* dispatching and ``may_have_consumed`` are committed before network I/O;
* usage, quota settlement and the accounting outbox are committed together;
* supply settlement is an idempotent compensation after accounting commits.

Concrete repositories implement :class:`GatewayLifecyclePort`.  The state
machine deliberately does not open independent repository transactions; this
prevents a caller from accidentally splitting the fixed lock order.

网关运行时契约与状态机。

覆盖请求/尝试生命周期、上游端口、恢复 worker 与 outbox 至少一次投递。
主链路状态：admit → prepare_attempt → dispatching → evidence → accounting。
"""

# 模块说明：实现 gateway_runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 gateway_runtime 使用标准接口完成其职责
import asyncio

# 装配 Awaitable, Callable, Mapping 依赖，使 gateway_runtime 使用标准接口完成其职责
from collections.abc import Awaitable, Callable, Mapping

# 装配 dataclass, field, replace 依赖，使 gateway_runtime 使用标准接口完成其职责
from dataclasses import dataclass, field, replace

# UTC terminal instants and monotonic durations deliberately use different clock domains.
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 gateway_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 Enum, StrEnum 依赖，使 gateway_runtime 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 hashlib 依赖，使 gateway_runtime 使用标准接口完成其职责
import hashlib

# Measure elapsed time independently of UTC clock adjustments.
from time import monotonic_ns

# 装配 Any, Protocol 依赖，使 gateway_runtime 使用标准接口完成其职责
from typing import Any, Protocol

# 网关各入口共享部署配置；不改变已持久化的请求或租约事实。
from app.background.item_logging import item_scope, log_item_result

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 上游网络边界为 HTTP 满池处理提供保守的消费风险标记。
from app.core.database_overload import mark_upstream_started

# 复用共享边界 app.domains.accounting.client_context，避免在本模块复制其规则
from app.domains.accounting.client_context import coding_session_from_snapshot

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingScope,
    CollectionAliasIdentity,
    NormalizedQuantitySnapshot,
    ScopeSnapshot,
    UsageNormalizationResult,
    quantize_amount,
    utc_datetime,
)

# Frozen affinity survives request context teardown and stream completion.
# 非流式和流式共用独立于 I/O 的周期续租机制。
from app.domains.accounting.gateway_heartbeat import PeriodicHeartbeat

# Model request identity accepts finite protocol decimals independently of financial snapshot restrictions.
from app.domains.accounting.gateway_payload import protocol_payload_hash

# 复用共享边界 app.domains.accounting.protocol_headers，避免在本模块复制其规则
from app.domains.accounting.protocol_headers import frozen_protocol_headers

# 复用共享边界 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
from app.domains.accounting.service_tier_observation import frozen_endpoint_identity, frozen_outbound_body


# 业务意图：Stable state-machine error safe to translate at the proxy boundary.
CAPACITY_FAILURES = frozenset(
    {
        "account_lease_capacity_exhausted",
        "window_capacity_exceeded",
        "provider_cap_exceeded",
        "pointed_provider_cap_exceeded",
    }
)
RETRY_TARGET_UNAVAILABLE = CAPACITY_FAILURES | {"no_schedulable_account"}


class GatewayStateError(RuntimeError):
    """
    Stable state-machine error safe to translate at the proxy boundary.

    网关状态机非法迁移或前置条件失败。
    """

    # 业务意图：保存状态机错误码与 HTTP 状态。
    def __init__(self, code: str, *, status_code: int = 409, message: str | None = None) -> None:
        """保存状态机错误码与 HTTP 状态。

        Args:
            code: 对外稳定的状态机错误码。
            status_code: 网关层应返回的 HTTP 状态码。
        """
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 保存 self.service_tier_policy 的阶段状态，供 __init__ 后续判断与输出复用
        self.service_tier_policy: dict[str, Any] | None = None
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message or code)


# 业务意图：请求生命周期状态：admitted/dispatching/accounting_pending/unknown 等。
class RequestLifecycleStatus(StrEnum):
    """请求生命周期状态：admitted/dispatching/accounting_pending/unknown 等。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 gateway_runtime 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 WAITING_QUOTA_CYCLE，作为当前流程的中间状态或输出数据。
    WAITING_QUOTA_CYCLE = "waiting_quota_cycle"
    # 准备 ADMITTED，作为当前流程的中间状态或输出数据。
    ADMITTED = "admitted"
    # 准备 RESERVED，作为当前流程的中间状态或输出数据。
    RESERVED = "reserved"
    # 准备 UPSTREAM_RUNNING，作为当前流程的中间状态或输出数据。
    UPSTREAM_RUNNING = "upstream_running"
    # 准备 ACCOUNTING_PENDING，作为当前流程的中间状态或输出数据。
    ACCOUNTING_PENDING = "accounting_pending"
    # 准备 ACCOUNTED，作为当前流程的中间状态或输出数据。
    ACCOUNTED = "accounted"
    # 准备 UNKNOWN_USAGE，作为当前流程的中间状态或输出数据。
    UNKNOWN_USAGE = "unknown_usage"
    # 准备 RELEASED，作为当前流程的中间状态或输出数据。
    RELEASED = "released"
    # 准备 FAILED，作为当前流程的中间状态或输出数据。
    FAILED = "failed"


# 业务意图：尝试生命周期状态：prepared/dispatching/succeeded/failed/unknown 等。
class AttemptLifecycleStatus(StrEnum):
    """尝试生命周期状态：prepared/dispatching/succeeded/failed/unknown 等。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 gateway_runtime 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 PREPARED，作为当前流程的中间状态或输出数据。
    PREPARED = "prepared"
    # 准备 DISPATCHING，作为当前流程的中间状态或输出数据。
    DISPATCHING = "dispatching"
    # 准备 SUCCEEDED，作为当前流程的中间状态或输出数据。
    SUCCEEDED = "succeeded"
    # 准备 FAILED_PRE_FIRST_BYTE，作为当前流程的中间状态或输出数据。
    FAILED_PRE_FIRST_BYTE = "failed_pre_first_byte"
    # 准备 FAILED_POST_FIRST_BYTE，作为当前流程的中间状态或输出数据。
    FAILED_POST_FIRST_BYTE = "failed_post_first_byte"
    # 准备 PARTIAL，作为当前流程的中间状态或输出数据。
    PARTIAL = "partial"
    # 准备 UNKNOWN_USAGE，作为当前流程的中间状态或输出数据。
    UNKNOWN_USAGE = "unknown_usage"
    # 准备 CANCELLED，作为当前流程的中间状态或输出数据。
    CANCELLED = "cancelled"


# 业务意图：Authoritative upstream consumption classification used by retry/recovery.
class ConsumptionDisposition(StrEnum):
    """
    Authoritative upstream consumption classification used by retry/recovery.

    消费处置：确定未消费 / 可能已消费 / 已确认消费。
    """

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 gateway_runtime 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 CONFIRMED_NO_USAGE，作为当前流程的中间状态或输出数据。
    CONFIRMED_NO_USAGE = "confirmed_no_usage"
    # 准备 USAGE_CONFIRMED，作为当前流程的中间状态或输出数据。
    USAGE_CONFIRMED = "usage_confirmed"
    # 准备 POSSIBLY_CONSUMED，作为当前流程的中间状态或输出数据。
    POSSIBLY_CONSUMED = "possibly_consumed"
    # 准备 CANCELLED_NO_USAGE，作为当前流程的中间状态或输出数据。
    CANCELLED_NO_USAGE = "cancelled_no_usage"


# 业务意图：Stable machine codes emitted by the production upstream adapter.
class UpstreamDispatchErrorCode(StrEnum):
    """Stable machine codes emitted by the production upstream adapter."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 gateway_runtime 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 UPSTREAM_HTTP_ERROR，作为当前流程的中间状态或输出数据。
    UPSTREAM_HTTP_ERROR = "upstream_http_error"


# 业务意图：Hash a protocol request while preserving finite JSON numeric values.
def request_payload_hash(body: Mapping[str, Any]) -> str:
    """
    Hash a protocol request while preserving finite JSON numeric values.

    请求体规范哈希，用于幂等。

    Args:
        body: 客户端请求体映射。

    Returns:
        对规范化请求体计算出的十六进制摘要。
    """

    # Protocol JSON supports finite inference decimals; historical JSON digests keep their exact bytes.
    return protocol_payload_hash(body)


# 业务意图：Hash the exact outbound payload independently from client idempotency.
def outbound_payload_hash(body: Mapping[str, Any]) -> str:
    """
    Hash the exact outbound payload independently from client idempotency.

    出站体规范哈希。

    Args:
        body: 已转换为供应商模型后的出站请求体。

    Returns:
        带版本标记的出站体摘要。
    """

    # Preserve the version-one wrapper and provider-model rewrite performed by the dispatch caller.
    return protocol_payload_hash(body, outbound=True)


# 业务意图：构造上游幂等键，保证换号重试与恢复可对齐同一逻辑请求。
def upstream_idempotency_key(request_id: str, attempt_no: int, payload_hash: str) -> str:
    """构造上游幂等键，保证换号重试与恢复可对齐同一逻辑请求。

    Args:
        request_id: 网关逻辑请求 ID。
        attempt_no: 当前供应尝试序号。
        payload_hash: 当前出站体摘要。

    Returns:
        受长度约束的上游幂等键。
    """
    # 调用 hexdigest 获取 digest，供后续业务分支继续处理。
    digest = hashlib.sha256(f"{request_id}\0{attempt_no}\0{payload_hash}".encode()).hexdigest()
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"gw-{digest[:61]}"


# 业务意图：请求身份：企业、request_id、幂等键与客户端协议。
@dataclass(frozen=True)
class RequestIdentity:
    """请求身份：企业、request_id、幂等键与客户端协议。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 access_key_id，作为当前流程的中间状态或输出数据。
    access_key_id: int
    # 准备 client_type，作为当前流程的中间状态或输出数据。
    client_type: str
    # 准备 client_idempotency_key，作为当前流程的中间状态或输出数据。
    client_idempotency_key: str | None
    # 准备 payload_hash，作为当前流程的中间状态或输出数据。
    payload_hash: str

    # 业务意图：校验请求身份字段。
    def __post_init__(self) -> None:
        """校验请求身份字段。"""
        # 企业和访问密钥是后续权限、计费和审计范围的正整数边界。
        if self.enterprise_id <= 0 or self.access_key_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("request identity ids must be positive")
        # 协议标识不能为空，并限制长度以匹配持久化字段和下游契约。
        if not self.client_type or len(self.client_type) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("client_type is invalid")
        # 幂等键如果提供，必须是非空且不超过接口约定的最大长度。
        if self.client_idempotency_key is not None and (
            not self.client_idempotency_key or len(self.client_idempotency_key) > 128
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("client_idempotency_key is invalid")
        # payload_hash 必须是完整 SHA-256 摘要，避免不同格式进入同一幂等域。
        if len(self.payload_hash) != 64:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("payload_hash must be sha256 hex")


# 业务意图：Explicit admission facts that are frozen with the logical request.
@dataclass(frozen=True)
class AdmissionContext:
    """
    Explicit admission facts that are frozen with the logical request.

    准入冻结上下文：额度预留、最大 attempt、路由与费率引用。
    """

    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int
    # 准备 user_primary_department_id，作为当前流程的中间状态或输出数据。
    user_primary_department_id: int
    # 准备 accounting_scope，作为当前流程的中间状态或输出数据。
    accounting_scope: AccountingScope
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None
    # 准备 project_id，作为当前流程的中间状态或输出数据。
    project_id: int | None
    # 准备 project_department_allocation_id，作为当前流程的中间状态或输出数据。
    project_department_allocation_id: int | None
    # 准备 scope_snapshot，作为当前流程的中间状态或输出数据。
    scope_snapshot: ScopeSnapshot
    # 准备 quota_account_id，作为当前流程的中间状态或输出数据。
    quota_account_id: int
    # 准备 routing_policy_id，作为当前流程的中间状态或输出数据。
    routing_policy_id: int
    # 准备 routing_policy_version，作为当前流程的中间状态或输出数据。
    routing_policy_version: int
    # 准备 routing_candidate_snapshot，作为当前流程的中间状态或输出数据。
    routing_candidate_snapshot: Mapping[str, Any]
    # 准备 max_billable_attempts，作为当前流程的中间状态或输出数据。
    max_billable_attempts: int = 1

    # 业务意图：校验准入上下文（额度预留、最大可计费 attempt 等）.
    def __post_init__(self) -> None:
        """校验准入上下文（额度预留、最大可计费 attempt 等）."""
        # 这些标识和最大 attempt 共同定义后续资源预留及重试的边界。
        for name in (
            "user_id",
            "user_primary_department_id",
            "quota_account_id",
            "routing_policy_id",
            "routing_policy_version",
            "max_billable_attempts",
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # bool 虽然是 int 子类，但不能作为业务 ID 或次数使用。
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{name} must be positive")
        # scope 必须使用领域枚举，防止字符串值绕过部门/项目分支约束。
        if not isinstance(self.accounting_scope, AccountingScope):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("accounting_scope is invalid")
        # 快照中的 scope 和用户身份必须与准入上下文保持一致。
        if self.scope_snapshot.accounting_scope is not self.accounting_scope:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("scope snapshot does not match accounting scope")
        # 根据 self.scope_snapshot.user_id != self.user_id 选择对应业务分支。
        if self.scope_snapshot.user_id != self.user_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("scope snapshot does not match user")
        # 根据 self.scope_snapshot.user_primary_department_id != self.user_primary_department_id 选择对应业务分支。
        if self.scope_snapshot.user_primary_department_id != self.user_primary_department_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("scope snapshot does not match primary department")
        # 部门计费只允许 department_id，不能同时携带项目字段。
        if self.accounting_scope is AccountingScope.DEPARTMENT:
            # 部门 scope 必须有正的部门 ID。
            if self.department_id is None or self.department_id <= 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("department scope requires department_id")
            # 项目字段属于另一种 scope，混入会导致计费边界不确定。
            if self.project_id is not None or self.project_department_allocation_id is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("department scope cannot contain project fields")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 项目 scope 不允许保留 department_id，避免两个范围同时生效。
            if self.department_id is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("project scope cannot contain department_id")
            # 项目 scope 必须同时绑定项目和项目部门分摊记录。
            if self.project_id is None or self.project_id <= 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("project scope requires project_id")
            # 根据 self.project_department_allocation_id is None or self.project_department_allocati… 选择对应业务分支。
            if self.project_department_allocation_id is None or self.project_department_allocation_id <= 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("project scope requires project_department_allocation_id")
        # 调用 dict 获取 snapshot，供后续业务分支继续处理。
        snapshot = dict(self.routing_candidate_snapshot)
        # 调用 get 获取 candidates，供后续业务分支继续处理。
        candidates = snapshot.get("candidates")
        # 调用 get 获取 checksum，供后续业务分支继续处理。
        checksum = snapshot.get("candidate_checksum")
        # 路由快照必须有候选列表，后续调度不能重新查询或自行扩大范围。
        if not isinstance(candidates, list) or not candidates:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("routing candidate snapshot must contain candidates")
        # 候选摘要用于证明快照完整性，必须保留 SHA-256 长度。
        if not isinstance(checksum, str) or len(checksum) != 64:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("routing candidate checksum is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "routing_candidate_snapshot", snapshot)


# 业务意图：Model identity and upper-bound quantities known before route selection.
@dataclass(frozen=True)
class GatewayAdmissionPricing:
    """Model identity and upper-bound quantities known before route selection."""

    # 准备 requested_model_raw，作为当前流程的中间状态或输出数据。
    requested_model_raw: str
    # 准备 collection_alias，作为当前流程的中间状态或输出数据。
    collection_alias: CollectionAliasIdentity
    # 准备 normalized_service_tier，作为当前流程的中间状态或输出数据。
    normalized_service_tier: str
    # 准备 estimated_quantities，作为当前流程的中间状态或输出数据。
    estimated_quantities: NormalizedQuantitySnapshot
    # 准备 admitted_at，作为当前流程的中间状态或输出数据。
    admitted_at: datetime

    # 业务意图：校验路由前已知的模型和服务等级，不解析企业价格目录。
    def __post_init__(self) -> None:
        """校验路由前已知的模型和服务等级，不解析企业价格目录。"""
        # 请求模型名和服务等级会被写入冻结快照，不能为空且必须受字段长度约束。
        if not self.requested_model_raw or len(self.requested_model_raw) > 255:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("requested_model_raw is invalid")
        # 根据 not self.normalized_service_tier or len(self.normalized_service_tier) > 32 选择对应业务分支。
        if not self.normalized_service_tier or len(self.normalized_service_tier) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("normalized_service_tier is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "admitted_at",
            utc_datetime(self.admitted_at, "admitted_at"),
        )

    # 业务意图：Serialize the route-independent admission inputs.
    def to_json(self) -> dict[str, Any]:
        """Serialize the route-independent admission inputs."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "requested_model_raw": self.requested_model_raw,
            "collection_alias": self.collection_alias.to_json(),
            "normalized_service_tier": self.normalized_service_tier,
            "estimated_quantities": self.estimated_quantities.to_json(),
            "admitted_at": self.admitted_at.isoformat(),
        }


# 业务意图：内存/端口层请求状态投影，驱动状态机跳转。
@dataclass(frozen=True)
class GatewayRequestState:
    """内存/端口层请求状态投影，驱动状态机跳转。"""

    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity: RequestIdentity
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: RequestLifecycleStatus
    # 准备 received_at，作为当前流程的中间状态或输出数据。
    received_at: datetime
    # 准备 admitted_at，作为当前流程的中间状态或输出数据。
    admitted_at: datetime | None
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: Decimal | None
    # 准备 quota_reservation_id，作为当前流程的中间状态或输出数据。
    quota_reservation_id: int | None
    # 准备 billable_attempt_count，作为当前流程的中间状态或输出数据。
    billable_attempt_count: int = 0
    # 调用 Decimal 获取 accumulated_quota_eq，供后续业务分支继续处理。
    accumulated_quota_eq: Decimal = Decimal("0")
    # 准备 response_snapshot，作为当前流程的中间状态或输出数据。
    failure_code: str | None = None
    response_snapshot: Any | None = None
    # 准备 admission_context，作为当前流程的中间状态或输出数据。
    admission_context: AdmissionContext | None = None
    # 准备 pricing_input，作为当前流程的中间状态或输出数据。
    pricing_input: GatewayAdmissionPricing | None = None

    # 业务意图：校验请求状态投影。
    def __post_init__(self) -> None:
        """校验请求状态投影。"""
        # 所有持久化时间先统一为带 UTC 的值，避免不同入口混用本地时间。
        object.__setattr__(self, "received_at", utc_datetime(self.received_at, "received_at"))
        # admitted_at 只在请求完成准入后存在，缺失时保留 None。
        if self.admitted_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "admitted_at", utc_datetime(self.admitted_at, "admitted_at"))
        # 估算额度和累计额度统一量化，确保后续比较与结算使用相同精度。
        if self.estimated_quota_eq is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "estimated_quota_eq", quantize_amount(self.estimated_quota_eq))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "accumulated_quota_eq", quantize_amount(self.accumulated_quota_eq))


# Heartbeat projections of one live attempt share this process-local timer.
@dataclass
class AttemptTiming:
    """Freeze one upstream duration before settlement or recovery work."""

    # A monotonic origin is never persisted or reconstructed in another process.
    started_ns: int = field(default_factory=lambda: monotonic_ns())
    # 保存 latency_ms 的阶段状态，供 gateway_runtime 后续判断与输出复用
    latency_ms: int | None = None
    # 保存 terminal_at 的阶段状态，供 gateway_runtime 后续判断与输出复用
    terminal_at: datetime | None = None


# Repository projections carry persisted facts; only a live attempt owns the optional local timer.
@dataclass(frozen=True)
class GatewayAttemptState:
    """单次供应尝试状态投影。"""

    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: AttemptLifecycleStatus
    # 准备 prepared_at，作为当前流程的中间状态或输出数据。
    prepared_at: datetime
    # 准备 heartbeat_at，作为当前流程的中间状态或输出数据。
    heartbeat_at: datetime
    # 准备 outbound_payload_hash，作为当前流程的中间状态或输出数据。
    outbound_payload_hash: str
    # 准备 upstream_idempotency_key，作为当前流程的中间状态或输出数据。
    upstream_idempotency_key: str
    # 准备 may_have_consumed，作为当前流程的中间状态或输出数据。
    may_have_consumed: bool = False
    # 准备 first_byte_received，作为当前流程的中间状态或输出数据。
    first_byte_received: bool = False
    # 准备 dispatch_started_at，作为当前流程的中间状态或输出数据。
    dispatch_started_at: datetime | None = None
    # 准备 terminal_at，作为当前流程的中间状态或输出数据。
    terminal_at: datetime | None = None
    # 准备 unknown_usage_deadline_at，作为当前流程的中间状态或输出数据。
    unknown_usage_deadline_at: datetime | None = None
    # 准备 reconciliation_required，作为当前流程的中间状态或输出数据。
    reconciliation_required: bool = False
    # 准备 response_snapshot，作为当前流程的中间状态或输出数据。
    response_snapshot: Any | None = None
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None = None
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int | None = None
    # 准备 provider_scope_key，作为当前流程的中间状态或输出数据。
    provider_scope_key: str | None = None
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int | None = None
    # 准备 account_scope_key，作为当前流程的中间状态或输出数据。
    account_scope_key: str | None = None
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int | None = None
    # 准备 served_collection_id，作为当前流程的中间状态或输出数据。
    served_collection_id: int | None = None
    # 准备 valuation_model_id，作为当前流程的中间状态或输出数据。
    valuation_model_id: int | None = None
    # 准备 quota_reservation_id，作为当前流程的中间状态或输出数据。
    quota_reservation_id: int | None = None
    # 准备 pricing_rule_id，作为当前流程的中间状态或输出数据。
    pricing_rule_id: int | None = None
    # 准备 pricing_rule_checksum，作为当前流程的中间状态或输出数据。
    pricing_rule_checksum: str | None = None
    # 准备 pricing_snapshot，作为当前流程的中间状态或输出数据。
    pricing_snapshot: Mapping[str, Any] | None = None
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: Decimal | None = None
    # 准备 cost_version_id_at_dispatch，作为当前流程的中间状态或输出数据。
    cost_version_id_at_dispatch: int | None = None
    # 准备 cost_resolution_status，作为当前流程的中间状态或输出数据。
    cost_resolution_status: str = "pending"
    # 准备 protocol，作为当前流程的中间状态或输出数据。
    protocol: str | None = None
    # 准备 provider_model_name，作为当前流程的中间状态或输出数据。
    provider_model_name: str | None = None

    # 恢复领取携带持久版本；仅领取者的后续写入需要匹配此 fence。
    recovery_version: int | None = None
    # Persisted duration survives replay; the shared live timer survives heartbeat refreshes only.
    latency_ms: int | None = None
    # 经 field 取得 timing，供 gateway_runtime 后续步骤使用
    timing: AttemptTiming | None = field(default=None, compare=False, repr=False)
    incomplete_usage: Mapping[str, Any] | None = field(default=None, compare=False, repr=False)
    failure_code: str | None = None

    # 业务意图：校验尝试状态投影。
    def __post_init__(self) -> None:
        """校验尝试状态投影。"""
        # attempt_no 是同一逻辑请求内的正整数序号。
        if self.attempt_no <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("attempt_no must be positive")
        # 可能为空的生命周期时间仍必须使用统一 UTC 基准。
        for name in (
            "prepared_at",
            "heartbeat_at",
            "dispatch_started_at",
            "terminal_at",
            "unknown_usage_deadline_at",
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # None 表示该阶段尚未发生，其余时间值需要规范化。
            if value is not None:
                # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                object.__setattr__(self, name, utc_datetime(value, name))
        # PREPARED 尚未接触上游，不能提前声明已经消费。
        if self.status is AttemptLifecycleStatus.PREPARED and self.may_have_consumed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("prepared attempt cannot have consumed upstream")
        # DISPATCHING 代表网络边界已经打开，必须保留可能消费的责任标记。
        if self.status is AttemptLifecycleStatus.DISPATCHING and not self.may_have_consumed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("dispatching attempt must retain liability")
        # 绑定 ID 只允许正整数；None 仍表示该阶段尚未完成绑定。
        for name in (
            "enterprise_id",
            "provider_id",
            "provider_account_id",
            "provider_model_id",
            "served_collection_id",
            "valuation_model_id",
            "quota_reservation_id",
            "pricing_rule_id",
            "cost_version_id_at_dispatch",
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # bool 不应被当作合法的数据库 ID。
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value <= 0):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{name} must be positive")
        # 成本解析状态限定在状态机和恢复逻辑认识的集合内。
        if self.cost_resolution_status not in {"pending", "resolved", "missing", "not_applicable"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("cost_resolution_status is invalid")
        # 已存在的价格规则摘要必须保持完整长度，供冻结规则校验使用。
        if self.pricing_rule_checksum is not None and len(self.pricing_rule_checksum) != 64:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("pricing_rule_checksum is invalid")
        # 映射类型复制为普通 dict，避免外部修改影响不可变状态投影。
        if self.pricing_snapshot is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "pricing_snapshot", dict(self.pricing_snapshot))
        # 估算额度在进入状态机前统一精度。
        if self.estimated_quota_eq is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "estimated_quota_eq",
                quantize_amount(self.estimated_quota_eq),
            )


# 业务意图：在构造上游派发命令前收窄并校验持久化绑定。
def _dispatch_bindings(
    attempt: GatewayAttemptState,
) -> tuple[int, int, str, int, str, int, int, int]:
    """在构造上游派发命令前收窄并校验持久化绑定。

    Args:
        attempt: 已准备的供应尝试状态。

    Returns:
        构造派发命令所需的企业、供应商、账户和模型绑定元组。

    Raises:
        GatewayStateError: 任一必需绑定尚未持久化时抛出。
    """
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id = attempt.enterprise_id
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id = attempt.provider_id
    # 准备 provider_scope_key，作为当前流程的中间状态或输出数据。
    provider_scope_key = attempt.provider_scope_key
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id = attempt.provider_account_id
    # 准备 account_scope_key，作为当前流程的中间状态或输出数据。
    account_scope_key = attempt.account_scope_key
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id = attempt.provider_model_id
    # 准备 served_collection_id，作为当前流程的中间状态或输出数据。
    served_collection_id = attempt.served_collection_id
    # 准备 valuation_model_id，作为当前流程的中间状态或输出数据。
    valuation_model_id = attempt.valuation_model_id
    # 派发必须携带完整的路由和计价绑定，缺任一项都不能安全访问上游。
    if (
        enterprise_id is None
        or provider_id is None
        or provider_scope_key is None
        or provider_account_id is None
        or account_scope_key is None
        or provider_model_id is None
        or served_collection_id is None
        or valuation_model_id is None
    ):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise GatewayStateError("attempt_dispatch_binding_incomplete", status_code=503)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (
        enterprise_id,
        provider_id,
        provider_scope_key,
        provider_account_id,
        account_scope_key,
        provider_model_id,
        served_collection_id,
        valuation_model_id,
    )


# 业务意图：准入落库命令：只冻结模型、估算数量和候选路由。
@dataclass(frozen=True)
class AdmissionCommand:
    """准入落库命令：只冻结模型、估算数量和候选路由。

    ``context`` 保存企业、额度账户和路由快照；真正的供应账户与价格规则在
    ``prepare_attempt`` 阶段结合候选快照确定。
    """

    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity: RequestIdentity
    # 准备 requested_model_raw，作为当前流程的中间状态或输出数据。
    requested_model_raw: str
    # 准备 protocol，作为当前流程的中间状态或输出数据。
    protocol: str
    # 准备 stream，作为当前流程的中间状态或输出数据。
    stream: bool
    # 准备 pricing_input，作为当前流程的中间状态或输出数据。
    pricing_input: GatewayAdmissionPricing
    # 准备 received_at，作为当前流程的中间状态或输出数据。
    received_at: datetime
    # 调用 field 获取 request_snapshot，供后续业务分支继续处理。
    request_snapshot: Mapping[str, Any] = field(default_factory=dict)
    # 准备 context，作为当前流程的中间状态或输出数据。
    context: AdmissionContext | None = None

    # 业务意图：校验准入命令。
    def __post_init__(self) -> None:
        """校验准入命令。"""
        # 请求模型名和协议会进入持久化 request，必须有值并受长度约束。
        if not self.requested_model_raw or len(self.requested_model_raw) > 255:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("requested_model_raw is invalid")
        # 协议字符串不能为空，避免状态机创建无法派发的请求。
        if not self.protocol or len(self.protocol) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("protocol is invalid")
        # stream 控制后续响应适配器，不能接受 truthy/falsy 的隐式替换。
        if not isinstance(self.stream, bool):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("stream must be a boolean")
        # 时间和快照复制后由不可变命令持有，防止调用方继续修改输入。
        object.__setattr__(self, "received_at", utc_datetime(self.received_at, "received_at"))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "request_snapshot", dict(self.request_snapshot))


# 业务意图：准备下一次 attempt 的命令（选账户、生成派发命令）。
@dataclass(frozen=True)
class PrepareAttemptCommand:
    """准备下一次 attempt 的命令（选账户、生成派发命令）。

    ``request`` 提供冻结候选和重试计数，``outbound_body`` 是尚未发送的出站载荷。
    """

    # 准备 request，作为当前流程的中间状态或输出数据。
    request: GatewayRequestState
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 outbound_body，作为当前流程的中间状态或输出数据。
    outbound_body: Mapping[str, Any]
    # 准备 prepared_at，作为当前流程的中间状态或输出数据。
    prepared_at: datetime


# 业务意图：上游派发证据：状态码、是否收首包、归一化 usage 等。
@dataclass(frozen=True)
class DispatchEvidence:
    """上游派发证据：状态码、是否收首包、归一化 usage 等。

    证据同时携带消费处置和是否可重试，供状态机决定结算、释放或标记 unknown。
    """

    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload: Any | None
    # 准备 normalization，作为当前流程的中间状态或输出数据。
    normalization: UsageNormalizationResult | None
    # 准备 first_byte_received，作为当前流程的中间状态或输出数据。
    first_byte_received: bool
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code: int | None = None
    # 准备 upstream_request_id，作为当前流程的中间状态或输出数据。
    upstream_request_id: str | None = None
    # 准备 cancelled_upstream，作为当前流程的中间状态或输出数据。
    cancelled_upstream: bool = False
    # 准备 disposition，作为当前流程的中间状态或输出数据。
    disposition: ConsumptionDisposition = ConsumptionDisposition.POSSIBLY_CONSUMED
    # 准备 retryable，作为当前流程的中间状态或输出数据。
    retryable: bool = False
    # 调用 field 获取 headers，供后续业务分支继续处理。
    headers: Mapping[str, str] = field(default_factory=dict)
    # 没有上游 HTTP 响应的派发失败也要保留错误码，供重试结束后映射协议错误。
    error_code: str | None = None
    # 保留有界读取的错误原文，非 JSON 上游响应也不能在客户端出口变成 null。
    raw_body: bytes | None = field(default=None, repr=False)
    incomplete_usage: Mapping[str, Any] | None = field(default=None, repr=False)
    # 经 field 取得 service_tier_observation，供 gateway_runtime 后续步骤使用
    service_tier_observation: Mapping[str, Any] = field(default_factory=dict)
    # 保存 ttft_ms 的阶段状态，供 gateway_runtime 后续判断与输出复用
    ttft_ms: float | None = None

    # 业务意图：校验派发证据。
    def __post_init__(self) -> None:
        """校验派发证据。"""
        # 消费处置是重试和额度责任判断的主分类，必须使用领域枚举。
        if not isinstance(self.disposition, ConsumptionDisposition):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("consumption disposition is invalid")
        # 已经成功归一化 usage 时，证据必然代表已确认消费，覆盖调用方的默认值。
        if self.normalization is not None and self.disposition is not ConsumptionDisposition.USAGE_CONFIRMED:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "disposition", ConsumptionDisposition.USAGE_CONFIRMED)
        # 下游读取响应头时使用大小写归一化的映射副本。
        object.__setattr__(
            self,
            "headers",
            {str(key).lower(): str(value) for key, value in dict(self.headers).items()},
        )


# 业务意图：上游派发命令：绑定账户、出站 body、幂等键、协议。
@dataclass(frozen=True)
class UpstreamDispatchCommand:
    """上游派发命令：绑定账户、出站 body、幂等键、协议。

    该命令是通过 attempt 快照得到的唯一网络发送输入，不能由上游适配器重新选路。
    """

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_scope_key，作为当前流程的中间状态或输出数据。
    provider_scope_key: str
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 account_scope_key，作为当前流程的中间状态或输出数据。
    account_scope_key: str
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int
    # 准备 served_collection_id，作为当前流程的中间状态或输出数据。
    served_collection_id: int
    # 准备 valuation_model_id，作为当前流程的中间状态或输出数据。
    valuation_model_id: int
    # 准备 protocol，作为当前流程的中间状态或输出数据。
    protocol: str
    # 准备 outbound_body，作为当前流程的中间状态或输出数据。
    outbound_body: Mapping[str, Any]
    # 准备 upstream_idempotency_key，作为当前流程的中间状态或输出数据。
    upstream_idempotency_key: str
    # 准备 deadline，作为当前流程的中间状态或输出数据。
    deadline: datetime
    # Persisted conversation digest is safe for upstream HTTP identity.
    coding_session: str | None = None
    # 保存 endpoint_identity 的阶段状态，供 gateway_runtime 后续判断与输出复用
    endpoint_identity: str | None = None
    # 经 field 取得 protocol_headers，供 gateway_runtime 后续步骤使用
    protocol_headers: Mapping[str, str] = field(default_factory=dict)
    # 保存 credential_identity 的阶段状态，供 gateway_runtime 后续判断与输出复用
    credential_identity: str | None = None
    # 经 field 取得 source_snapshot，供 gateway_runtime 后续步骤使用
    source_snapshot: Mapping[str, Any] = field(default_factory=dict)

    # 业务意图：校验派发命令。
    def __post_init__(self) -> None:
        """校验派发命令。"""
        # 调用 object.__setattr__ 完成 __post_init__ 此阶段的边界操作
        object.__setattr__(
            self, "protocol_headers", frozen_protocol_headers({"protocol_headers": self.protocol_headers})
        )
        # 所有路由和计价绑定必须是正整数，避免发送到不完整的账户/模型组合。
        for name in (
            "enterprise_id",
            "attempt_no",
            "provider_id",
            "provider_account_id",
            "provider_model_id",
            "served_collection_id",
            "valuation_model_id",
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # bool 不应被当作合法的数据库 ID。
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{name} must be positive")
        # request_id、协议和上游幂等键共同确定网络发送身份。
        if not self.request_id or len(self.request_id) > 64:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("request_id is invalid")
        # 根据 not self.protocol or len(self.protocol) > 32 选择对应业务分支。
        if not self.protocol or len(self.protocol) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("protocol is invalid")
        # 根据 not self.upstream_idempotency_key or len(self.upstream_idempotency_key) > 128 选择对应业务分支。
        if not self.upstream_idempotency_key or len(self.upstream_idempotency_key) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("upstream_idempotency_key is invalid")
        # Dispatch commands may only contain bounded printable identity headers.
        if self.coding_session is not None and (
            not isinstance(self.coding_session, str)
            or not 0 < len(self.coding_session) <= 256
            or not all(32 <= ord(char) < 127 for char in self.coding_session)
        ):
            # 终止 __post_init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("coding_session is invalid")
        # 截止时间和出站 body 归一化后作为不可变派发命令使用。
        object.__setattr__(self, "deadline", utc_datetime(self.deadline, "deadline"))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "outbound_body", dict(self.outbound_body))


# 业务意图：上游派发错误，携带稳定 code、处置、重试和结构化 HTTP 状态。
class UpstreamDispatchError(RuntimeError):
    """上游派发错误，携带稳定 code、处置、重试和结构化 HTTP 状态。

    ``disposition`` 决定额度责任，``retryable`` 只决定是否可以在尚未交付字节时换号重试。
    """

    # 业务意图：保存错误信息与可重试标记。
    def __init__(
        self,
        code: str | UpstreamDispatchErrorCode,
        *,
        disposition: ConsumptionDisposition,
        retryable: bool,
        upstream_status_code: int | None = None,
        # 仅用于传递真实 HTTP 错误；消费处置与重试仍由原有字段决定。
        upstream_body: bytes | None = None,
        upstream_headers: Mapping[str, str] | None = None,
        evidence: DispatchEvidence | None = None,
    ) -> None:
        """保存错误信息与可重试标记。"""
        # 枚举错误码对外使用其稳定字符串，调用方传入字符串时保持原值。
        self.code = code.value if isinstance(code, UpstreamDispatchErrorCode) else code
        # 准备 self.disposition，作为当前流程的中间状态或输出数据。
        self.disposition = disposition
        # 准备 self.retryable，作为当前流程的中间状态或输出数据。
        self.retryable = retryable
        # 准备 self.upstream_status_code，作为当前流程的中间状态或输出数据。
        self.upstream_status_code = upstream_status_code
        # 原文和适配器已过滤的响应头供最终失败透传，不把响应正文作为异常日志文案。
        self.upstream_body = upstream_body
        # 经 dict 取得 self.upstream_headers，供 __init__ 后续步骤使用
        self.upstream_headers = dict(upstream_headers or {})
        self.evidence = evidence
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.code)


# 业务意图：派发结果：终态证据或流句柄。
@dataclass(frozen=True)
class DispatchResult:
    """派发结果：终态证据或流句柄。"""

    # 准备 request，作为当前流程的中间状态或输出数据。
    request: GatewayRequestState
    # 准备 attempt，作为当前流程的中间状态或输出数据。
    attempt: GatewayAttemptState
    # 准备 evidence，作为当前流程的中间状态或输出数据。
    evidence: DispatchEvidence | None
    # 准备 replayed，作为当前流程的中间状态或输出数据。
    replayed: bool = False


# 业务意图：恢复处置建议：补结算/标记失败/继续等待。
class RecoveryDisposition(StrEnum):
    """恢复处置建议：补结算/标记失败/继续等待。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 gateway_runtime 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 USAGE_CONFIRMED，作为当前流程的中间状态或输出数据。
    USAGE_CONFIRMED = "usage_confirmed"
    # 准备 NO_USAGE_CONFIRMED，作为当前流程的中间状态或输出数据。
    NO_USAGE_CONFIRMED = "no_usage_confirmed"
    # 准备 UNKNOWN，作为当前流程的中间状态或输出数据。
    UNKNOWN = "unknown"


# 业务意图：恢复探测得到的证据。
@dataclass(frozen=True)
class RecoveryEvidence:
    """恢复探测得到的证据。"""

    # 准备 disposition，作为当前流程的中间状态或输出数据。
    disposition: RecoveryDisposition
    # 准备 evidence，作为当前流程的中间状态或输出数据。
    evidence: DispatchEvidence | None = None


# 业务意图：Transactional gateway persistence and cross-domain resource boundary.
class GatewayLifecyclePort(Protocol):
    """
    Transactional gateway persistence and cross-domain resource boundary.

    Implementations of ``prepare_attempt`` must lock in this exact order inside
    one transaction: request/quota reservation, provider cap projection,
    account windows, account lease, provider attempt.

    网关生命周期端口：准入到结算/恢复的状态写入边界。
    """

    # 业务意图：准入落库或幂等重放请求。
    async def admit(self, command: AdmissionCommand) -> tuple[GatewayRequestState, bool]:
        """准入落库或幂等重放请求。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：准备 attempt 并返回派发命令。
    async def prepare_attempt(self, command: PrepareAttemptCommand) -> tuple[GatewayAttemptState, bool]:
        """准备 attempt 并返回派发命令。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：标记 attempt 为 dispatching（可能已消费）.
    async def mark_dispatching(self, attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """标记 attempt 为 dispatching（可能已消费）."""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：刷新 attempt 心跳。
    async def heartbeat(self, attempt: GatewayAttemptState, *, at: datetime) -> GatewayAttemptState:
        """刷新 attempt 心跳。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：持久化终态 raw usage 证据。
    async def persist_attempt_evidence(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """持久化终态 raw usage 证据。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：用量入账并结算预冻结额度。
    async def account_usage(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState, Decimal]:
        """用量入账并结算预冻结额度。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：无用量终态（未消费）收尾并释放预留。
    async def finish_without_usage(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """无用量终态（未消费）收尾并释放预留。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：标记 unknown_usage，等待恢复或 deadline 估算。
    async def mark_unknown(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        deadline_at: datetime,
        at: datetime,
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """标记 unknown_usage，等待恢复或 deadline 估算。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：供应侧窗口/租约结算。
    async def settle_supply(self, attempt: GatewayAttemptState, *, confirmed_quota_eq: Decimal, at: datetime) -> None:
        """供应侧窗口/租约结算。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：列出 stale/unknown 恢复候选。
    async def recovery_candidates(
        self, *, stale_before: datetime, limit: int
    ) -> tuple[tuple[GatewayRequestState, GatewayAttemptState], ...]:
        """列出 stale/unknown 恢复候选。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：恢复路径补入账。
    async def resume_accounting(
        self, request: GatewayRequestState, attempt: GatewayAttemptState, *, at: datetime
    ) -> tuple[GatewayRequestState, GatewayAttemptState]:
        """恢复路径补入账。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：上游端口抽象。
class UpstreamPort(Protocol):
    """上游端口抽象。"""

    # 业务意图：执行一次上游派发。
    async def dispatch(self, command: UpstreamDispatchCommand) -> DispatchEvidence:
        """执行一次上游派发。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：取消上游请求。
    async def cancel(self, attempt: GatewayAttemptState) -> RecoveryEvidence:
        """取消上游请求。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：探测上游终态以恢复 unknown。
    async def recover(self, attempt: GatewayAttemptState) -> RecoveryEvidence:
        """探测上游终态以恢复 unknown。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# Keep the observation boundary separate from settlement and output validation.
def finish_attempt_timing(attempt: GatewayAttemptState, *, now: datetime | None = None) -> GatewayAttemptState:
    """Freeze live timing without inventing durations for recovered or unsent attempts."""
    timing = attempt.timing
    # 根据 timing 识别可提前完成的路径，避免继续执行后续步骤
    if timing is None:
        # 将 attempt 交还调用方，作为 finish_attempt_timing 的处理结果
        return attempt
    # Shared mutation is synchronous, so a late heartbeat cannot discard the first terminal sample.
    if timing.terminal_at is None:
        # 经 max 取得 timing.latency_ms，供 finish_attempt_timing 后续步骤使用
        timing.latency_ms = max(0, (monotonic_ns() - timing.started_ns) // 1_000_000)
        # Clamp UTC ordering if wall time moves backwards, while duration remains monotonic.
        at = utc_datetime(now or datetime.now(UTC), "now")
        # 经 max 取得 timing.terminal_at，供 finish_attempt_timing 后续步骤使用
        timing.terminal_at = max(at, attempt.dispatch_started_at or attempt.prepared_at, attempt.prepared_at)
    # Repeated finalization projects the same frozen sample instead of measuring cleanup time.
    return replace(attempt, latency_ms=timing.latency_ms, terminal_at=timing.terminal_at)


# Network boundaries own timing; lifecycle ports own the corresponding committed terminal facts.
class GatewayStateMachine:
    """
    Execute the durable request chain without hiding the network boundary.

    网关状态机：编排 admit/dispatch/stream 终态与断连。
    """

    # 业务意图：注入生命周期端口与上游端口，并校验 unknown 责任窗口。
    def __init__(
        self,
        lifecycle: GatewayLifecyclePort,
        upstream: UpstreamPort,
        *,
        unknown_usage_ttl: timedelta | None = None,
        heartbeat_seconds: float | None = None,
    ) -> None:
        """注入生命周期端口与上游端口，并校验 unknown 责任窗口。

        Args:
            lifecycle: 负责请求/尝试持久化和额度资源边界的端口。
            upstream: 负责网络派发、取消和恢复探测的端口。
            unknown_usage_ttl: 无法确认用量时等待恢复的最大时长。
            heartbeat_seconds: 网络派发期间的周期续租间隔。
        """
        # unknown 窗口必须为正，否则恢复 worker 没有有效的截止时间。
        # 仅默认值来自配置，显式注入的无效期限仍拒绝而非悄悄改成默认值。
        if unknown_usage_ttl is None:
            # 经 timedelta 取得 unknown_usage_ttl，供 __init__ 后续步骤使用
            unknown_usage_ttl = timedelta(seconds=settings.GATEWAY_UNKNOWN_USAGE_TTL_SECONDS)
        # 用 unknown_usage_ttl、timedelta 守住此处前置约束，不满足合法路径时立即拒绝继续
        if unknown_usage_ttl <= timedelta(0):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("unknown_usage_ttl must be positive")
        # 准备 self._lifecycle，作为当前流程的中间状态或输出数据。
        self._lifecycle = lifecycle
        # 准备 self._upstream，作为当前流程的中间状态或输出数据。
        self._upstream = upstream
        # 准备 self._unknown_usage_ttl，作为当前流程的中间状态或输出数据。
        self._unknown_usage_ttl = unknown_usage_ttl
        # 普通请求与流式入口使用同一配置周期；显式注入继续支持隔离的时钟测试。
        self._heartbeat_seconds = (
            settings.GATEWAY_HEARTBEAT_INTERVAL_SECONDS if heartbeat_seconds is None else heartbeat_seconds
        )

    # 业务意图：执行准入命令并返回请求状态及是否为幂等重放。
    async def admit(self, command: AdmissionCommand) -> tuple[GatewayRequestState, bool]:
        """执行准入命令并返回请求状态及是否为幂等重放。

        Args:
            command: 已完成鉴权、内容校验和路由冻结的准入命令。

        Returns:
            持久化请求状态以及端口是否复用了已有请求。

        Raises:
            GatewayStateError: 幂等重放的 payload 摘要与当前命令不一致时抛出。
        """
        # 调用 admit 获取 (request, replayed)，供后续业务分支继续处理。
        request, replayed = await self._lifecycle.admit(command)
        # 端口报告重放时必须再次核对摘要，防止错误地复用不同请求体。
        if replayed and request.identity.payload_hash != command.identity.payload_hash:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("idempotency_payload_conflict", status_code=409)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return request, replayed

    # 业务意图：执行一次非流式 attempt 的准备、网络派发和终态收尾。
    async def _start_dispatch(
        self, request: GatewayRequestState, attempt: GatewayAttemptState, *, at: datetime
    ) -> GatewayAttemptState:
        """Release all holds when the final check rejects an unsent request."""
        try:
            return await self._lifecycle.mark_dispatching(attempt, at=at)
        except GatewayStateError as exc:
            if exc.code in {"quota_cycle_unavailable", "collection_source_revoked"}:
                await self._lifecycle.finish_without_usage(
                    request, replace(attempt, failure_code=exc.code), final_attempt=True, at=at
                )
            raise

    async def dispatch_attempt(
        self,
        request: GatewayRequestState,
        *,
        attempt_no: int,
        outbound_body: Mapping[str, Any],
        protocol: str,
        final_attempt: bool,
        deadline: datetime | None = None,
        now: datetime | None = None,
        renew_user_limit: Callable[[], Awaitable[None]] | None = None,
    ) -> DispatchResult:
        """
        执行一次非流式 attempt 的准备、网络派发和终态收尾。

        标记 dispatching → 上游 dispatch → 成功则证据落库+入账；
        可重试错误且未超 max_attempts 时由调用方换号；
        可能已消费但无证据则 mark_unknown。

        Args:
            request: 当前逻辑请求状态。
            attempt_no: 要准备的 attempt 序号。
            outbound_body: 面向供应商模型转换后的请求体。
            protocol: 客户端协议类型。
            final_attempt: 当前 attempt 是否已经是本轮最后一次。
            deadline: 可选的上游截止时间。
            now: 可选的当前时间，便于测试和恢复使用稳定时钟。
            renew_user_limit: 可选的用户并发限流续租回调。

        Returns:
            端口更新后的请求、attempt 和可用派发证据。

        Raises:
            asyncio.CancelledError: 取消收尾完成后继续向调用方传播取消。
        """
        # 调用 utc_datetime 获取 at，供后续业务分支继续处理。
        at = utc_datetime(now or datetime.now(UTC), "now")
        # 先持久化准备动作，端口负责按候选快照选择账户并处理幂等重入。
        attempt, replayed = await self._lifecycle.prepare_attempt(
            PrepareAttemptCommand(request, attempt_no, dict(outbound_body), at)
        )
        # 根据 replayed 选择对应业务分支。
        if replayed:
            # 重放请求不拥有新的网络发送权，避免并发调用重复向供应商发包。
            return DispatchResult(request, attempt, None, True)

        # 该提交是网络围栏；成功后在拿到正面证据前，所有失败都按可能已消费处理。
        # Reservation work may take time; the dispatch fence uses its own current UTC timestamp.
        attempt = await self._start_dispatch(
            request, attempt, at=max(at, utc_datetime(now or datetime.now(UTC), "now"))
        )

        # 持续保留最新 attempt 快照，结算和取消必须使用最后一次续租后的状态。
        async def renew() -> None:
            """串行刷新供应侧责任和可选的用户限流租约。"""
            # 复用并允许修改外层函数的状态 attempt
            nonlocal attempt
            # PeriodicHeartbeat owns the single interval deadline, avoiding duplicate cancellation during SQL cleanup.
            attempt = await self.heartbeat(attempt)
            # 依据 renew_user_limit 区分处理路径，保证 renew 只执行适用分支
            if renew_user_limit is not None:
                # 等待 renew_user_limit 完成 renew 此阶段的边界操作
                await renew_user_limit()

        async def dispatch_upstream(command: UpstreamDispatchCommand) -> DispatchEvidence:
            """Freeze the network interval before heartbeat cleanup and settlement."""
            # Every actual dispatch starts independently after its reservation/fence commits.
            nonlocal attempt
            # 经 replace 取得 attempt，供 dispatch_upstream 后续步骤使用
            attempt = replace(attempt, timing=AttemptTiming())
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 心跳子任务共用同一对象；开始调用后标记不再因重试而清除。
                mark_upstream_started()
                # 将 self._upstream.dispatch、command 交还调用方，作为 dispatch_upstream 的处理结果
                return await self._upstream.dispatch(command)
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # Failed and cancelled operations produce the same timing evidence as success.
                finish_attempt_timing(attempt, now=now)

        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 先停止并等待心跳退出，再结算、释放或将控制权交给重试。
            async with PeriodicHeartbeat(renew, interval=self._heartbeat_seconds) as heartbeat:
                # 从持久化 attempt 提取完整路由/计价绑定，禁止网络层自行重新选路。
                (
                    enterprise_id,
                    provider_id,
                    provider_scope_key,
                    provider_account_id,
                    account_scope_key,
                    provider_model_id,
                    served_collection_id,
                    valuation_model_id,
                ) = _dispatch_bindings(attempt)
                # 构造唯一的上游派发命令；deadline 来自冻结状态或调用边界。
                evidence = await heartbeat.wait(
                    dispatch_upstream(
                        UpstreamDispatchCommand(
                            enterprise_id=enterprise_id,
                            request_id=attempt.request_id,
                            attempt_no=attempt.attempt_no,
                            provider_id=provider_id,
                            provider_scope_key=provider_scope_key,
                            provider_account_id=provider_account_id,
                            account_scope_key=account_scope_key,
                            provider_model_id=provider_model_id,
                            served_collection_id=served_collection_id,
                            valuation_model_id=valuation_model_id,
                            protocol=protocol,
                            endpoint_identity=frozen_endpoint_identity(attempt.pricing_snapshot),
                            protocol_headers=frozen_protocol_headers(attempt.pricing_snapshot),
                            credential_identity=(attempt.pricing_snapshot or {}).get("credential_identity"),
                            source_snapshot=dict(attempt.pricing_snapshot or {}),
                            outbound_body={
                                **frozen_outbound_body(outbound_body, attempt.pricing_snapshot),
                                **({"model": attempt.provider_model_name} if attempt.provider_model_name else {}),
                            },
                            upstream_idempotency_key=attempt.upstream_idempotency_key,
                            deadline=deadline or (at + timedelta(seconds=settings.GATEWAY_ATTEMPT_DEADLINE_SECONDS)),
                            # Reuse the admission digest for every attempt, including streamed retries.
                            coding_session=coding_session_from_snapshot(
                                request.admission_context.routing_candidate_snapshot
                                if request.admission_context
                                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                                else {}
                            ),
                        )
                    )
                )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # Project the observation again in case a finishing heartbeat returned a new ORM state.
            attempt = finish_attempt_timing(attempt, now=now)
            # 保存 at 的阶段状态，供 dispatch_attempt 后续判断与输出复用
            at = attempt.terminal_at or utc_datetime(now or datetime.now(UTC), "now")
            # 调用方断连时先走 unknown/取消收尾，再把取消信号交还给上层。
            await self._handle_disconnect(request, attempt, at=at)
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except UpstreamDispatchError as error:
            # Failure timestamps and unknown liability begin at the actual terminal boundary.
            attempt = finish_attempt_timing(attempt, now=now)
            # 保存 at 的阶段状态，供 dispatch_attempt 后续判断与输出复用
            at = attempt.terminal_at or utc_datetime(now or datetime.now(UTC), "now")
            # 明确未消费的错误可以释放预留；其他处置必须进入 unknown 恢复窗口。
            if error.evidence is not None:
                return await self._complete_from_evidence(
                    request,
                    attempt,
                    error.evidence,
                    final_attempt=final_attempt,
                    at=at,
                )
            if error.disposition in {
                ConsumptionDisposition.CONFIRMED_NO_USAGE,
                ConsumptionDisposition.CANCELLED_NO_USAGE,
            }:
                request, attempt = await self._lifecycle.finish_without_usage(
                    request,
                    replace(attempt, failure_code=error.code),
                    final_attempt=final_attempt or not error.retryable,
                    at=at,
                )
                evidence = DispatchEvidence(
                    payload=None,
                    normalization=None,
                    first_byte_received=False,
                    status_code=error.upstream_status_code,
                    disposition=error.disposition,
                    retryable=error.retryable,
                    error_code=error.code,
                    raw_body=error.upstream_body,
                    headers=error.upstream_headers,
                )
                return DispatchResult(request, attempt, evidence)
            request, attempt = await self._lifecycle.mark_unknown(
                request,
                replace(attempt, failure_code=error.code),
                deadline_at=at + self._unknown_usage_ttl,
                at=at,
            )
            return DispatchResult(request, attempt, None)
        except BaseException:
            # Unexpected dispatch/heartbeat failures also need a fresh terminal observation.
            attempt = finish_attempt_timing(attempt, now=now)
            # 保存 at 的阶段状态，供 dispatch_attempt 后续判断与输出复用
            at = attempt.terminal_at or utc_datetime(now or datetime.now(UTC), "now")
            # 未分类异常同样无法证明未消费，统一保留 unknown 责任而不误释放额度。
            request, attempt = await self._lifecycle.mark_unknown(
                request,
                attempt,
                deadline_at=at + self._unknown_usage_ttl,
                at=at,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return DispatchResult(request, attempt, None)

        # 正常取得上游证据后，统一走证据持久化、额度结算和供应侧收尾。
        # Local accounting must not extend the already finished upstream duration.
        attempt = finish_attempt_timing(attempt, now=now)
        # 保存 at 的阶段状态，供 dispatch_attempt 后续判断与输出复用
        at = attempt.terminal_at or utc_datetime(now or datetime.now(UTC), "now")
        # 将 self._complete_from_evidence、request、attempt、evidence… 交还调用方，作为 dispatch_attempt 的处理结果
        return await self._complete_from_evidence(
            request,
            attempt,
            evidence,
            final_attempt=final_attempt,
            at=at,
        )

    # 业务意图：持久化网络围栏并返回冻结的流式派发命令。
    async def prepare_stream_attempt(
        self,
        request: GatewayRequestState,
        *,
        attempt_no: int,
        outbound_body: Mapping[str, Any],
        protocol: str,
        deadline: datetime | None = None,
        now: datetime | None = None,
    ) -> tuple[GatewayAttemptState, UpstreamDispatchCommand | None, bool]:
        """
        持久化网络围栏并返回冻结的流式派发命令。

        The caller owns the upstream byte stream only when ``replayed`` is false.
        A replay never receives a command, preventing duplicate network sends.

        Args:
            request: 当前逻辑请求状态。
            attempt_no: 要准备的流式 attempt 序号。
            outbound_body: 面向供应商模型的出站请求体。
            protocol: 客户端协议类型。
            deadline: 可选的上游截止时间。
            now: 可选的当前时间。

        Returns:
            attempt、冻结的上游命令和是否为幂等重放。

        Raises:
            GatewayStateError: attempt 绑定不完整时释放未发送预留并抛出。
        """

        # 调用 utc_datetime 获取 at，供后续业务分支继续处理。
        at = utc_datetime(now or datetime.now(UTC), "now")
        # 先创建或重放 attempt；只有非重放结果才拥有新的网络发送权。
        attempt, replayed = await self._lifecycle.prepare_attempt(
            PrepareAttemptCommand(request, attempt_no, dict(outbound_body), at)
        )
        # 重放只返回状态，不构造派发命令，避免流式请求重复开流。
        if replayed:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return attempt, None, True
        # 标记成功后网络责任生效，后续打开失败由调用方按处置分类处理。
        # Keep the dispatch timestamp separate from potentially slow preparation.
        attempt = await self._start_dispatch(
            request, attempt, at=max(at, utc_datetime(now or datetime.now(UTC), "now"))
        )
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 从冻结 attempt 提取派发所需的完整绑定，保持流式和非流式使用同一校验。
            (
                enterprise_id,
                provider_id,
                provider_scope_key,
                provider_account_id,
                account_scope_key,
                provider_model_id,
                served_collection_id,
                valuation_model_id,
            ) = _dispatch_bindings(attempt)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except GatewayStateError:
            # 绑定不完整意味着尚未安全打开上游，可释放本次未发送的预留后再传播错误。
            await self._lifecycle.finish_without_usage(
                request, attempt, final_attempt=True, at=max(at, utc_datetime(now or datetime.now(UTC), "now"))
            )
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 返回携带冻结路由、幂等键和用量指针的命令，后续不会重新选账户。
        # Replays and rejected bindings never start a timer; this authorized stream does.
        return (
            replace(attempt, timing=AttemptTiming()),
            UpstreamDispatchCommand(
                enterprise_id=enterprise_id,
                request_id=attempt.request_id,
                attempt_no=attempt.attempt_no,
                provider_id=provider_id,
                provider_scope_key=provider_scope_key,
                provider_account_id=provider_account_id,
                account_scope_key=account_scope_key,
                provider_model_id=provider_model_id,
                served_collection_id=served_collection_id,
                valuation_model_id=valuation_model_id,
                protocol=protocol,
                endpoint_identity=frozen_endpoint_identity(attempt.pricing_snapshot),
                protocol_headers=frozen_protocol_headers(attempt.pricing_snapshot),
                credential_identity=(attempt.pricing_snapshot or {}).get("credential_identity"),
                source_snapshot=dict(attempt.pricing_snapshot or {}),
                outbound_body={
                    **frozen_outbound_body(outbound_body, attempt.pricing_snapshot),
                    **({"model": attempt.provider_model_name} if attempt.provider_model_name else {}),
                },
                upstream_idempotency_key=attempt.upstream_idempotency_key,
                deadline=deadline or (at + timedelta(seconds=settings.GATEWAY_ATTEMPT_DEADLINE_SECONDS)),
                # Reuse the admission digest for every attempt, including streamed retries.
                coding_session=coding_session_from_snapshot(
                    request.admission_context.routing_candidate_snapshot if request.admission_context else {}
                ),
            ),
            False,
        )

    # 业务意图：持久化中继流收集到的终态证据并完成结算。
    async def complete_stream_attempt(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool = True,
        now: datetime | None = None,
    ) -> DispatchResult:
        """
        持久化中继流收集到的终态证据并完成结算。

        Args:
            request: 当前逻辑请求状态。
            attempt: 已完成网络中继的 attempt 状态。
            evidence: 上游流自然结束或校验后得到的证据。
            final_attempt: 当前 attempt 是否为本轮最后一次。
            now: 可选的当前时间。

        Returns:
            完成证据处理后的请求、attempt 和证据。
        """

        # The relay may already have frozen timing before output validation or audit writes.
        attempt = finish_attempt_timing(attempt, now=now)
        # 保存 at 的阶段状态，供 complete_stream_attempt 后续判断与输出复用
        at = attempt.terminal_at or utc_datetime(now or datetime.now(UTC), "now")
        # 流式读取层只负责收集证据，统一交给非流式共用的结算编排。
        return await self._complete_from_evidence(request, attempt, evidence, final_attempt=final_attempt, at=at)

    # 业务意图：打开配置的上游流，不向调用方暴露上游端口实现。
    async def open_upstream_stream(self, command: UpstreamDispatchCommand) -> Any:
        """
        打开配置的上游流，不向调用方暴露上游端口实现。

        ``stream-open`` 阶段尚未向客户端交付字节，失败时仍可由适配器换号重试。

        Args:
            command: 已冻结路由和出站载荷的上游命令。

        Returns:
            上游异步字节流句柄。

        Raises:
            GatewayStateError: 注入的上游端口不提供流式打开能力时抛出。
        """

        # 调用 getattr 获取 opener，供后续业务分支继续处理。
        opener = getattr(self._upstream, "open_stream", None)
        # 生产流式适配器必须显式提供 open_stream，缺失时不能退化为普通 dispatch。
        if not callable(opener):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("upstream_stream_runtime_incomplete", status_code=503)
        # 开流也可能在返回句柄前产生消费，必须在等待上游端口前记录。
        mark_upstream_started()
        # 将 opener、command 交还调用方，作为 open_upstream_stream 的处理结果
        return await opener(command)

    # 业务意图：对流式开流失败分类，并保留尚未确认的额度责任。
    async def fail_stream_attempt(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        error: UpstreamDispatchError,
        *,
        final_attempt: bool = True,
        now: datetime | None = None,
    ) -> DispatchResult:
        """
        对流式开流失败分类，并保留尚未确认的额度责任。

        Args:
            request: 当前逻辑请求状态。
            attempt: 已标记 dispatching 的 attempt 状态。
            error: 上游开流阶段返回的分类错误。
            final_attempt: 当前 attempt 是否为本轮最后一次。
            now: 可选的当前时间。

        Returns:
            未消费证据或 unknown 状态组成的派发结果。
        """

        # A failed open or interrupted stream retains the duration of this attempt only.
        attempt = finish_attempt_timing(attempt, now=now)
        # 保存 at 的阶段状态，供 fail_stream_attempt 后续判断与输出复用
        at = attempt.terminal_at or utc_datetime(now or datetime.now(UTC), "now")
        if error.evidence is not None:
            return await self._complete_from_evidence(
                request, attempt, error.evidence, final_attempt=final_attempt, at=at
            )
        if error.disposition in {
            ConsumptionDisposition.CONFIRMED_NO_USAGE,
            ConsumptionDisposition.CANCELLED_NO_USAGE,
        }:
            # 调用 finish_without_usage 获取 (request, attempt)，供后续业务分支继续处理。
            request, attempt = await self._lifecycle.finish_without_usage(
                request,
                replace(attempt, failure_code=error.code),
                final_attempt=final_attempt or not error.retryable,
                at=at,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return DispatchResult(
                request,
                attempt,
                DispatchEvidence(
                    payload=None,
                    normalization=None,
                    first_byte_received=False,
                    status_code=error.upstream_status_code,
                    disposition=error.disposition,
                    retryable=error.retryable,
                    # 消费处置用于释放预留，错误码用于保留此次派发失败的对外结果。
                    error_code=error.code,
                ),
            )
        # 其他处置无法证明没有消费，必须保留 unknown 责任等待恢复。
        request, attempt = await self._lifecycle.mark_unknown(
            request,
            attempt,
            deadline_at=at + self._unknown_usage_ttl,
            at=at,
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return DispatchResult(request, attempt, None)

    # 业务意图：尝试取消上游，并在缺少证据时保留额度责任。
    async def disconnect_stream_attempt(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        now: datetime | None = None,
    ) -> None:
        """
        尝试取消上游，并在缺少证据时保留额度责任。

        Args:
            request: 当前逻辑请求状态。
            attempt: 已经越过网络围栏的 attempt 状态。
            now: 可选的当前时间。
        """

        # 断连后仍先让统一处理函数向上游请求取消，再根据恢复证据决定终态。
        # Cancellation recovery must not extend the interrupted stream's duration.
        attempt = finish_attempt_timing(attempt, now=now)
        # 等待 self._handle_disconnect 完成 disconnect_stream_attempt 此阶段的边界操作
        await self._handle_disconnect(
            request,
            attempt,
            at=attempt.terminal_at or utc_datetime(now or datetime.now(UTC), "now"),
        )

    # 业务意图：把流式中继心跳转发到生命周期端口。
    async def heartbeat(self, attempt: GatewayAttemptState, *, now: datetime | None = None) -> GatewayAttemptState:
        """把流式中继心跳转发到生命周期端口。

        Args:
            attempt: 当前正在派发的 attempt。
            now: 可选的心跳时间。

        Returns:
            刷新后的 attempt 状态。

        Raises:
            GatewayStateError: attempt 已不处于 dispatching 状态时抛出。
        """
        # 只有已越过网络围栏的 attempt 才能续租，其他状态的心跳说明调用方已失步。
        if attempt.status is not AttemptLifecycleStatus.DISPATCHING:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayStateError("attempt_not_dispatching")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        refreshed = await self._lifecycle.heartbeat(
            attempt,
            at=utc_datetime(now or datetime.now(UTC), "now"),
        )
        # ORM reloads cannot reconstruct this process-local timer; retain the shared observation.
        return replace(refreshed, timing=attempt.timing)

    # 业务意图：处理客户端断连：优先取消，缺少正面证据时进入 unknown。
    async def _handle_disconnect(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        *,
        at: datetime,
    ) -> None:
        """处理客户端断连：优先取消，缺少正面证据时进入 unknown。

        Args:
            request: 当前逻辑请求状态。
            attempt: 已标记 dispatching 的 attempt。
            at: 本次断连收尾采用的 UTC 时间。
        """
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 取消端口可能取得无用量、已确认用量或无法确认的恢复证据。
            recovered = await self._upstream.cancel(attempt)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException:
            # 取消调用本身失败时不能假设未消费，按 unknown 继续保留责任。
            recovered = RecoveryEvidence(RecoveryDisposition.UNKNOWN)
        # 只有上游明确确认没有用量时才释放预留。
        if recovered.disposition is RecoveryDisposition.NO_USAGE_CONFIRMED:
            # 调用 finish_without_usage 完成当前阶段的外部交互或状态处理。
            await self._lifecycle.finish_without_usage(request, attempt, final_attempt=True, at=at)
        # 根据 recovered.disposition is RecoveryDisposition.USAGE_CONFIRMED and recovered.eviden… 选择对应业务分支。
        elif recovered.disposition is RecoveryDisposition.USAGE_CONFIRMED and recovered.evidence:
            # 调用 _complete_from_evidence 完成当前阶段的外部交互或状态处理。
            await self._complete_from_evidence(request, attempt, recovered.evidence, final_attempt=True, at=at)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 未得到无用量确认且没有可用于结算的完整证据时，进入恢复截止窗口。
            await self._lifecycle.mark_unknown(
                request,
                attempt,
                deadline_at=at + self._unknown_usage_ttl,
                at=at,
            )

    # 业务意图：基于派发证据完成用量归一化、持久化和供应结算。
    async def _complete_from_evidence(
        self,
        request: GatewayRequestState,
        attempt: GatewayAttemptState,
        evidence: DispatchEvidence,
        *,
        final_attempt: bool,
        at: datetime,
    ) -> DispatchResult:
        """基于派发证据完成用量归一化、持久化和供应结算。

        Args:
            request: 当前逻辑请求状态。
            attempt: 当前供应尝试状态。
            evidence: 上游适配器返回的原始派发证据。
            final_attempt: 当前 attempt 是否是本轮最后一次。
            at: 本次结算使用的 UTC 时间。

        Returns:
            结算后的请求、attempt 和最终证据。
        """
        # 非最终 attempt 只有在已确认用量或明确不可重试时才可以结束当前结算。
        completion_is_final = final_attempt or evidence.normalization is not None or not evidence.retryable
        if evidence.normalization is None and evidence.disposition is ConsumptionDisposition.POSSIBLY_CONSUMED:
            attempt = replace(
                attempt,
                incomplete_usage=evidence.incomplete_usage,
                failure_code=evidence.error_code or "upstream_usage_unknown",
            )
        # 没有归一化 usage 时，根据消费处置选择释放预留或保留 unknown 责任。
        if evidence.normalization is None:
            # 明确未消费的证据可以释放本次预留；是否终结请求由 completion_is_final 决定。
            if evidence.disposition in {
                ConsumptionDisposition.CONFIRMED_NO_USAGE,
                ConsumptionDisposition.CANCELLED_NO_USAGE,
            }:
                # 调用 finish_without_usage 获取 (request, attempt)，供后续业务分支继续处理。
                request, attempt = await self._lifecycle.finish_without_usage(
                    request,
                    replace(attempt, failure_code=evidence.error_code),
                    final_attempt=completion_is_final,
                    at=at,
                )
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return DispatchResult(request, attempt, evidence)
            # 其他无归一化证据无法证明未消费，进入恢复窗口而不释放额度。
            request, attempt = await self._lifecycle.mark_unknown(
                request,
                attempt,
                deadline_at=at + self._unknown_usage_ttl,
                at=at,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return DispatchResult(request, attempt, evidence)

        # 先持久化原始证据和终态 attempt；崩溃后从 accounting_pending 恢复，不再次访问上游。
        request, attempt = await self._lifecycle.persist_attempt_evidence(
            request,
            attempt,
            evidence,
            at=at,
        )
        # The evidence commit also retains quota/supply liability and exposes a durable fenced job.
        if getattr(self._lifecycle, "defer_settlement", False):
            # 复用共享边界 app.domains.integrations，避免在本模块复制其规则
            from app.domains.integrations import request_audit

            # 调用 request_audit.mark_settlement_handoff 完成 _complete_from_evidence 此阶段的边界操作
            request_audit.mark_settlement_handoff(request_id=request.request_id, attempt_no=attempt.attempt_no)
            # 将 DispatchResult、request、attempt、evidence 交还调用方，作为 _complete_from_evidence 的处理结果
            return DispatchResult(request, attempt, evidence)

        # 生命周期事务在返回前同时写入不可变用量事实、结算额度并追加 outbox 事件。
        from app.domains.integrations import request_audit

        # 调用 emit 完成当前阶段的外部交互或状态处理。
        await request_audit.emit(stage="settlement")
        # 调用 account_usage 获取 (request, attempt, attempt_amount)，供后续业务分支继续处理。
        request, attempt, attempt_amount = await self._lifecycle.account_usage(
            request,
            attempt,
            evidence,
            final_attempt=completion_is_final,
            at=at,
        )
        # 账务提交后再幂等结算供应侧窗口/租约，confirmed 数量来自同一 attempt。
        await self._lifecycle.settle_supply(attempt, confirmed_quota_eq=attempt_amount, at=at)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        # 供应结算事务已提交，向调用者返回完整完成态；中途失败仍由持久 pending 状态恢复。
        request = replace(
            request,
            status=RequestLifecycleStatus.ACCOUNTED if completion_is_final else RequestLifecycleStatus.ADMITTED,
        )
        # 将 DispatchResult、request、attempt、evidence 交还调用方，作为 _complete_from_evidence 的处理结果
        return DispatchResult(request, attempt, evidence)


# 业务意图：Recover stale durable attempts without ever blindly redispatching.
class GatewayRecoveryWorker:
    """
    Recover stale durable attempts without ever blindly redispatching.

    网关恢复 worker：处理卡死与 unknown 负债。
    """

    # 业务意图：注入生命周期与上游端口，并复用同一状态机证据收尾逻辑。
    def __init__(
        self,
        lifecycle: GatewayLifecyclePort,
        upstream: UpstreamPort,
        *,
        unknown_usage_ttl: timedelta | None = None,
    ) -> None:
        """注入生命周期与上游端口，并复用同一状态机证据收尾逻辑。"""
        # 准备 self._lifecycle，作为当前流程的中间状态或输出数据。
        self._lifecycle = lifecycle
        # 准备 self._upstream，作为当前流程的中间状态或输出数据。
        self._upstream = upstream
        # 调用 GatewayStateMachine 获取 self._machine，供后续业务分支继续处理。
        # 恢复 worker 与在线请求冻结同一 unknown 责任窗口，既有 deadline 仍以数据库为准。
        if unknown_usage_ttl is None:
            # 经 timedelta 取得 unknown_usage_ttl，供 __init__ 后续步骤使用
            unknown_usage_ttl = timedelta(seconds=settings.GATEWAY_UNKNOWN_USAGE_TTL_SECONDS)
        # 经 GatewayStateMachine 取得 self._machine，供 __init__ 后续步骤使用
        self._machine = GatewayStateMachine(lifecycle, upstream, unknown_usage_ttl=unknown_usage_ttl)
        # 准备 self._unknown_usage_ttl，作为当前流程的中间状态或输出数据。
        self._unknown_usage_ttl = unknown_usage_ttl

    # 业务意图：执行一轮恢复：领取候选、探测上游并完成结算或继续保留 unknown。
    async def run_once(
        self,
        *,
        stale_before: datetime,
        now: datetime | None = None,
        limit: int = 100,
    ) -> dict[str, int]:
        """执行一轮恢复：领取候选、探测上游并完成结算或继续保留 unknown。

        Args:
            stale_before: 只处理早于该时间的 stale/unknown 候选。
            now: 可选的当前时间。
            limit: 本轮最多领取的候选数量，最终限制在 1～5000。

        Returns:
            各类恢复结果的数量统计。
        """
        # 调用 utc_datetime 获取 at，供后续业务分支继续处理。
        at = utc_datetime(now or datetime.now(UTC), "now")
        # 准备 counts，作为当前流程的中间状态或输出数据。
        counts = {"prepared_cancelled": 0, "recovered": 0, "unknown": 0, "accounted": 0}
        # 先由生命周期端口领取候选，避免 worker 自行扫描或重新创建状态。
        candidates = await self._lifecycle.recovery_candidates(
            stale_before=utc_datetime(stale_before, "stale_before"),
            limit=max(1, min(limit, 5000)),
        )
        # 每个候选只执行一次当前状态允许的恢复动作，并累计可观测结果。
        for request, attempt in candidates:
            # 准备 identifiers，作为当前流程的中间状态或输出数据。
            identifiers = {
                "enterprise_id": attempt.enterprise_id,
                "request_id": attempt.request_id,
                "attempt_no": attempt.attempt_no,
            }
            # 准备 recovery_error，作为当前流程的中间状态或输出数据。
            recovery_error: BaseException | None = None
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            # 活请求或另一个恢复者已经推进版本时，丢弃当前条目的旧判断。
            try:
                # 把资源使用限定在 item_scope('gateway_attempt', identifiers) 内，退出时交还上下文管理器收尾
                with item_scope("gateway_attempt", identifiers):
                    # 尚未越过网络围栏的 prepared attempt 可以安全释放，不需要访问上游。
                    if attempt.status is AttemptLifecycleStatus.PREPARED:
                        # 调用 finish_without_usage 完成当前阶段的外部交互或状态处理。
                        await self._lifecycle.finish_without_usage(request, attempt, final_attempt=True, at=at)
                        # 准备 counts['prepared_cancelled']，作为当前流程的中间状态或输出数据。
                        counts["prepared_cancelled"] += 1
                        # 根据当前条件调整循环控制流。
                        continue
                    # 已持久化证据但账务尚未完成的请求直接恢复入账，避免再次探测上游。
                    if request.status is RequestLifecycleStatus.ACCOUNTING_PENDING:
                        # 调用 resume_accounting 完成当前阶段的外部交互或状态处理。
                        await self._lifecycle.resume_accounting(request, attempt, at=at)
                        # 准备 counts['accounted']，作为当前流程的中间状态或输出数据。
                        counts["accounted"] += 1
                        # 根据当前条件调整循环控制流。
                        continue
                    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                    try:
                        # 其他候选需要向上游查询终态，恢复端口负责幂等探测。
                        recovered = await self._upstream.recover(attempt)
                    # 捕获当前阶段的失败并按统一错误语义向上层传递。
                    except BaseException as exc:
                        # 准备 recovery_error，作为当前流程的中间状态或输出数据。
                        recovery_error = exc
                        # 探测异常不能证明未消费，转换为 unknown 继续等待下一轮。
                        recovered = RecoveryEvidence(RecoveryDisposition.UNKNOWN)
                    # 已确认用量时复用状态机的证据归一化和结算流程。
                    if recovered.disposition is RecoveryDisposition.USAGE_CONFIRMED and recovered.evidence:
                        # 调用 _complete_from_evidence 获取 result，供后续业务分支继续处理。
                        result = await self._machine._complete_from_evidence(
                            request, attempt, recovered.evidence, final_attempt=True, at=at
                        )
                        # 结算后仍为 unknown 表示证据不满足当前产品规则，不能计入 recovered。
                        if result.request.status is RequestLifecycleStatus.UNKNOWN_USAGE:
                            # 准备 counts['unknown']，作为当前流程的中间状态或输出数据。
                            counts["unknown"] += 1
                            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                            log_item_result(
                                "unknown",
                                entity="gateway_attempt",
                                identifiers=identifiers,
                                reason_code="recovery_evidence_insufficient",
                            )
                        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                        else:
                            # 准备 counts['recovered']，作为当前流程的中间状态或输出数据。
                            counts["recovered"] += 1
                    # 上游明确没有用量时释放 attempt 预留并视为恢复完成。
                    elif recovered.disposition is RecoveryDisposition.NO_USAGE_CONFIRMED:
                        # 调用 finish_without_usage 完成当前阶段的外部交互或状态处理。
                        await self._lifecycle.finish_without_usage(request, attempt, final_attempt=True, at=at)
                        # 准备 counts['recovered']，作为当前流程的中间状态或输出数据。
                        counts["recovered"] += 1
                    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                    else:
                        # 仍无终态证据时只为尚未进入 unknown 的 attempt 设置恢复截止时间。
                        if attempt.status is not AttemptLifecycleStatus.UNKNOWN_USAGE:
                            # 调用 mark_unknown 完成当前阶段的外部交互或状态处理。
                            await self._lifecycle.mark_unknown(
                                request,
                                attempt,
                                deadline_at=at + self._unknown_usage_ttl,
                                at=at,
                            )
                        # 准备 counts['unknown']，作为当前流程的中间状态或输出数据。
                        counts["unknown"] += 1
                        # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                        log_item_result(
                            "unknown",
                            entity="gateway_attempt",
                            identifiers=identifiers,
                            reason_code="upstream_recovery_error" if recovery_error else "upstream_outcome_unknown",
                            error=recovery_error,
                        )
            # 丢失领取权只跳过当前条目，不中断批次中的其他恢复任务。
            except GatewayStateError as exc:
                # 用 exc.code 守住此处前置约束，不满足合法路径时立即拒绝继续
                if exc.code != "recovery_claim_lost":
                    # 终止 run_once 此条失败路径，将异常交给调用方决定后续处理
                    raise
                # 调用 log_item_result 完成 run_once 此阶段的边界操作
                log_item_result(
                    "pending",
                    entity="gateway_attempt",
                    identifiers=identifiers,
                    reason_code="recovery_claim_lost",
                )
        # 将 counts 交还调用方，作为 run_once 的处理结果
        return counts


# 业务意图：outbox 投递信封，携带事件身份、摘要、载荷和尝试次数。
@dataclass(frozen=True)
class OutboxEnvelope:
    """outbox 投递信封，携带事件身份、摘要、载荷和尝试次数。"""

    # 准备 event_id，作为当前流程的中间状态或输出数据。
    event_id: str
    # 准备 payload_hash，作为当前流程的中间状态或输出数据。
    payload_hash: str
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload: Mapping[str, Any]
    # 准备 attempts，作为当前流程的中间状态或输出数据。
    attempts: int = 0


# 业务意图：outbox 投递端口。
class OutboxDeliveryPort(Protocol):
    """outbox 投递端口。"""

    # 业务意图：声明待投递批次。
    async def claim(self, *, limit: int) -> tuple[OutboxEnvelope, ...]:
        """声明待投递批次。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：发布事件。
    async def publish(self, event: OutboxEnvelope) -> None:
        """发布事件。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：标记已投递。
    async def mark_delivered(self, event_id: str, payload_hash: str) -> None:
        """标记已投递。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：标记投递失败。
    async def mark_failed(self, event_id: str, payload_hash: str, error_code: str) -> None:
        """标记投递失败。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：Publish claimed events; failures stay available for a later pass.
class AtLeastOnceOutboxDispatcher:
    """
    Publish claimed events; failures stay available for a later pass.

    至少一次 outbox 投递器。
    """

    # 业务意图：注入声明、发布和结果标记端口。
    def __init__(self, delivery: OutboxDeliveryPort) -> None:
        """注入声明、发布和结果标记端口。"""
        # 准备 self._delivery，作为当前流程的中间状态或输出数据。
        self._delivery = delivery

    # 业务意图：执行一轮至少一次语义的 outbox 投递。
    async def run_once(self, *, limit: int = 100) -> dict[str, int]:
        """执行一轮至少一次语义的 outbox 投递。

        Args:
            limit: 本轮最多声明的事件数，最终限制在 1～5000。

        Returns:
            成功标记和失败标记的数量统计。
        """
        # 准备 delivered, failed，作为当前流程的中间状态或输出数据。
        delivered = failed = 0
        # 先声明有限批次；未成功标记的事件由端口保留给后续轮次。
        for event in await self._delivery.claim(limit=max(1, min(limit, 5000))):
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 发布成功后再写 delivered，避免下游失败时丢失可重试事件。
                await self._delivery.publish(event)
                # 调用 mark_delivered 完成当前阶段的外部交互或状态处理。
                await self._delivery.mark_delivered(event.event_id, event.payload_hash)
                # 准备 delivered，作为当前流程的中间状态或输出数据。
                delivered += 1
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException as error:
                # 发布或标记失败都记录稳定错误摘要，事件仍由端口按至少一次语义保留。
                await self._delivery.mark_failed(
                    event.event_id,
                    event.payload_hash,
                    str(getattr(error, "code", type(error).__name__))[:64],
                )
                # 准备 failed，作为当前流程的中间状态或输出数据。
                failed += 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"delivered": delivered, "failed": failed}


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AdmissionCommand",
    "AdmissionContext",
    "AtLeastOnceOutboxDispatcher",
    "AttemptLifecycleStatus",
    "ConsumptionDisposition",
    "DispatchEvidence",
    "DispatchResult",
    "GatewayAdmissionPricing",
    "GatewayAttemptState",
    "GatewayLifecyclePort",
    "GatewayRecoveryWorker",
    "GatewayRequestState",
    "GatewayStateError",
    "GatewayStateMachine",
    "OutboxDeliveryPort",
    "OutboxEnvelope",
    "PrepareAttemptCommand",
    "RecoveryDisposition",
    "RecoveryEvidence",
    "RequestIdentity",
    "RequestLifecycleStatus",
    "UpstreamDispatchCommand",
    "UpstreamDispatchError",
    "UpstreamDispatchErrorCode",
    "UpstreamPort",
    "outbound_payload_hash",
    "request_payload_hash",
    "upstream_idempotency_key",
]
