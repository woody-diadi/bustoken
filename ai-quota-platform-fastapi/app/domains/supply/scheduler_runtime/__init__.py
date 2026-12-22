"""Accounting provider-account scheduler and local window gates."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 复用共享边界 app.domains.supply.scheduler_runtime.attempts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.attempts import (
    AcquireSupplyAttemptCommand,
    AttemptStartCommand,
    CleanupIssue,
    ReservationDisposition,
    SupplyAttempt,
    SupplyAttemptBinding,
    SupplyAttemptCapacityError,
    SupplyAttemptCompletion,
    SupplyOrchestrator,
    cleanup_issues_from,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    BlockReason,
    CandidateDecision,
    CandidateFacts,
    ClaimBackendUnavailableError,
    ConfirmWindowsCommand,
    CredentialReadiness,
    NativeBalance,
    NoSchedulableAccountError,
    ReleaseWindowsCommand,
    ReservationBundle,
    ReserveWindowsCommand,
    SchedulingRequest,
    SchedulingResult,
    ScoreBreakdown,
    ScoreWeights,
    UnsupportedResetRuleError,
    UpstreamWindow,
    UpstreamWindowStatus,
    WindowCapacityExceededError,
    WindowPolicy,
    WindowPolicyFenceError,
    WindowRepositoryUnavailableError,
    WindowReservation,
    WindowReservationConflictError,
    WindowReservationExpiredError,
    WindowReservationNotFoundError,
    WindowType,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.fakes import (
    FakeRedisWindowClaimAccelerator,
    InMemorySupplySchedulerRepository,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.redis_account_slots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.redis_account_slots import (
    RedisAccountLeaseSlotBackend,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.repository，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.repository import (
    SqlAlchemySupplySchedulerRepository,
    SqlAlchemyWindowReservationRepository,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.reservations，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.reservations import WindowReservationService

# 复用共享边界 app.domains.supply.scheduler_runtime.scheduler，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.scheduler import SupplyScheduler

# 复用共享边界 app.domains.supply.scheduler_runtime.snapshots，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.snapshots import (
    CandidateSnapshot,
    FallbackQpsLimiter,
    KnownSnapshotBuckets,
    PeriodicSnapshotRebuilder,
    RedisSchedulerSnapshotStore,
    RouteSnapshot,
    SchedulerSnapshotReader,
    SnapshotBackendUnavailableError,
    SnapshotBucket,
    SnapshotCandidateRepository,
    SnapshotError,
    SnapshotFallbackRateLimitedError,
    SnapshotFenceError,
    SnapshotMetadata,
    SnapshotOutboxBatch,
    SnapshotOutboxEvent,
    SnapshotOutboxPoller,
    SnapshotOutboxSource,
    SnapshotPollResult,
    SnapshotReadResult,
    SnapshotReadStatus,
    SnapshotRebuildResult,
    SnapshotSourceUnavailableError,
    deserialize_candidate_snapshot,
    deserialize_route_snapshot,
    serialize_candidate_snapshot,
    serialize_route_snapshot,
)

# 复用共享边界 app.domains.supply.scheduler_runtime.waiting，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.waiting import (
    AccountSlotWaiter,
    AccountWaitCancelledError,
    AccountWaitingTicket,
    AccountWaitQueueBackendUnavailableError,
    AccountWaitQueueFenceError,
    AccountWaitQueueFullError,
    AccountWaitTimeoutError,
    RedisAccountWaitQueueBackend,
)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccountSlotWaiter",
    "AccountWaitCancelledError",
    "AccountWaitQueueBackendUnavailableError",
    "AccountWaitQueueFenceError",
    "AccountWaitQueueFullError",
    "AccountWaitTimeoutError",
    "AccountWaitingTicket",
    "AcquireSupplyAttemptCommand",
    "AttemptStartCommand",
    "BlockReason",
    "CandidateDecision",
    "CandidateFacts",
    "CandidateSnapshot",
    "ClaimBackendUnavailableError",
    "CleanupIssue",
    "ConfirmWindowsCommand",
    "CredentialReadiness",
    "FakeRedisWindowClaimAccelerator",
    "FallbackQpsLimiter",
    "InMemorySupplySchedulerRepository",
    "KnownSnapshotBuckets",
    "NativeBalance",
    "NoSchedulableAccountError",
    "PeriodicSnapshotRebuilder",
    "RedisAccountLeaseSlotBackend",
    "RedisAccountWaitQueueBackend",
    "RedisSchedulerSnapshotStore",
    "ReleaseWindowsCommand",
    "ReservationBundle",
    "ReservationDisposition",
    "ReserveWindowsCommand",
    "RouteSnapshot",
    "SchedulerSnapshotReader",
    "SchedulingRequest",
    "SchedulingResult",
    "ScoreBreakdown",
    "ScoreWeights",
    "SnapshotBackendUnavailableError",
    "SnapshotBucket",
    "SnapshotCandidateRepository",
    "SnapshotError",
    "SnapshotFallbackRateLimitedError",
    "SnapshotFenceError",
    "SnapshotMetadata",
    "SnapshotOutboxBatch",
    "SnapshotOutboxEvent",
    "SnapshotOutboxPoller",
    "SnapshotOutboxSource",
    "SnapshotPollResult",
    "SnapshotReadResult",
    "SnapshotReadStatus",
    "SnapshotRebuildResult",
    "SnapshotSourceUnavailableError",
    "SqlAlchemySupplySchedulerRepository",
    "SqlAlchemyWindowReservationRepository",
    "SupplyAttempt",
    "SupplyAttemptBinding",
    "SupplyAttemptCapacityError",
    "SupplyAttemptCompletion",
    "SupplyOrchestrator",
    "SupplyScheduler",
    "UnsupportedResetRuleError",
    "UpstreamWindow",
    "UpstreamWindowStatus",
    "WindowCapacityExceededError",
    "WindowPolicy",
    "WindowPolicyFenceError",
    "WindowRepositoryUnavailableError",
    "WindowReservation",
    "WindowReservationConflictError",
    "WindowReservationExpiredError",
    "WindowReservationNotFoundError",
    "WindowReservationService",
    "WindowType",
    "cleanup_issues_from",
    "deserialize_candidate_snapshot",
    "deserialize_route_snapshot",
    "serialize_candidate_snapshot",
    "serialize_route_snapshot",
]
