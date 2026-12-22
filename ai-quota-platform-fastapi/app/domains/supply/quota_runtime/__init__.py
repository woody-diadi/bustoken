"""统一的配额来源、观测和投影运行时公共导出。"""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 复用共享边界 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    STANDARD_WINDOWS,
    AccountQuotaTarget,
    QuotaAcquisitionMode,
    QuotaAuthScheme,
    QuotaCredentialHandle,
    QuotaDataQuality,
    QuotaErrorCategory,
    QuotaFailure,
    QuotaFetchRequest,
    QuotaObservationResult,
    QuotaObservationSource,
    QuotaObservationStatus,
    QuotaResourceKey,
    QuotaResourceMode,
    QuotaTransportError,
    QuotaTransportRequest,
    QuotaTransportResponse,
    QuotaTransportResponseTooLargeError,
    QuotaTransportSecurityError,
    QuotaTransportTimeoutError,
    QuotaTransportUnavailableError,
    QuotaWindowSnapshot,
    QuotaWindowStatus,
    QuotaWindowType,
)

# 复用共享边界 app.domains.supply.quota_runtime.persistence，避免在本模块复制其规则
from app.domains.supply.quota_runtime.persistence import (
    AccountQuotaProjectionService,
    PersistQuotaObservationCommand,
    QuotaProjectionConflictError,
    QuotaProjectionPersistenceResult,
)

# 复用共享边界 app.domains.supply.quota_runtime.persistence_fakes，避免在本模块复制其规则
from app.domains.supply.quota_runtime.persistence_fakes import (
    InMemoryQuotaProjectionRepository,
)

# 复用共享边界 app.domains.supply.quota_runtime.presets，避免在本模块复制其规则
from app.domains.supply.quota_runtime.presets import (
    QUOTA_SOURCE_PRESETS,
    public_quota_source_presets,
    quota_source_preset,
)

# 复用共享边界 app.domains.supply.quota_runtime.source，避免在本模块复制其规则
from app.domains.supply.quota_runtime.source import (
    ActiveHttpQuotaSource,
    ActiveHttpRequestDefinition,
    QuotaSourceConfigurationError,
    QuotaSourceDefinition,
    QuotaSourceValidator,
    RestrictedJsonPath,
    SourcePollPolicy,
)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "QUOTA_SOURCE_PRESETS",
    "STANDARD_WINDOWS",
    "AccountQuotaProjectionService",
    "AccountQuotaTarget",
    "ActiveHttpQuotaSource",
    "ActiveHttpRequestDefinition",
    "InMemoryQuotaProjectionRepository",
    "PersistQuotaObservationCommand",
    "QuotaAcquisitionMode",
    "QuotaAuthScheme",
    "QuotaCredentialHandle",
    "QuotaDataQuality",
    "QuotaErrorCategory",
    "QuotaFailure",
    "QuotaFetchRequest",
    "QuotaObservationResult",
    "QuotaObservationSource",
    "QuotaObservationStatus",
    "QuotaProjectionConflictError",
    "QuotaProjectionPersistenceResult",
    "QuotaResourceKey",
    "QuotaResourceMode",
    "QuotaSourceConfigurationError",
    "QuotaSourceDefinition",
    "QuotaSourceValidator",
    "QuotaTransportError",
    "QuotaTransportRequest",
    "QuotaTransportResponse",
    "QuotaTransportResponseTooLargeError",
    "QuotaTransportSecurityError",
    "QuotaTransportTimeoutError",
    "QuotaTransportUnavailableError",
    "QuotaWindowSnapshot",
    "QuotaWindowStatus",
    "QuotaWindowType",
    "RestrictedJsonPath",
    "SourcePollPolicy",
    "public_quota_source_presets",
    "quota_source_preset",
]
