"""Internal quota-governance domain models."""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 对外统一导出治理域模型，具体台账、作用域和状态约束由 models.py 维护。
from app.domains.governance.models import (
    AccessKey,
    AccessKeyIssuance,
    Department,
    OperationReasonCode,
    Project,
    ProjectDepartmentAllocation,
    ProjectQuotaClosure,
    ProjectQuotaClosureLine,
    QuotaAccount,
    QuotaAssessmentExemptionAllocation,
    QuotaBalanceProjection,
    QuotaCycle,
    QuotaCyclePolicy,
    QuotaCycleWaitingRequest,
    QuotaLedgerEntry,
    QuotaReservation,
    QuotaReservationEvent,
    QuotaTransaction,
)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AccessKey",
    "AccessKeyIssuance",
    "Department",
    "OperationReasonCode",
    "Project",
    "ProjectDepartmentAllocation",
    "ProjectQuotaClosure",
    "ProjectQuotaClosureLine",
    "QuotaAccount",
    "QuotaAssessmentExemptionAllocation",
    "QuotaBalanceProjection",
    "QuotaCycle",
    "QuotaCyclePolicy",
    "QuotaCycleWaitingRequest",
    "QuotaLedgerEntry",
    "QuotaReservation",
    "QuotaReservationEvent",
    "QuotaTransaction",
]
