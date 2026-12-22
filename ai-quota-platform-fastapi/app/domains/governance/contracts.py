"""Runtime contracts for the QUOTA-EQ governance ledger."""

# 模块说明：实现 contracts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 contracts 使用标准接口完成其职责
from collections.abc import Mapping

# 装配 dataclass 依赖，使 contracts 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 contracts 使用标准接口完成其职责
from datetime import datetime

# 装配 ROUND_HALF_UP, Decimal, InvalidOperation 依赖，使 contracts 使用标准接口完成其职责
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# 装配 StrEnum 依赖，使 contracts 使用标准接口完成其职责
from enum import StrEnum

# 装配 Any 依赖，使 contracts 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.utils.canonical_json，避免在本模块复制其规则
from app.utils.canonical_json import canonical_json as canonical_json

# 复用共享边界 app.utils.canonical_json，避免在本模块复制其规则
from app.utils.canonical_json import payload_digest as payload_hash

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc as as_utc

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime as db_time

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as utc_now


# 调用 Decimal 获取 AMOUNT_QUANTUM，供后续业务分支继续处理。
ISSUANCE_RULE_VERSION = "key-issuance-v1"


def cycle_is_open(cycle: Any, at: datetime) -> bool:
    """Use the same half-open UTC period before admitting, reserving or dispatching."""
    return (
        cycle is not None
        and cycle.status == "active"
        and db_time(cycle.period_start) <= db_time(at) < db_time(cycle.period_end)
    )


AMOUNT_QUANTUM = Decimal("0.000000000001")
# 调用 Decimal 获取 ZERO，供后续业务分支继续处理。
ZERO = Decimal("0")
# 默认原因模板是新企业初始化的基线，实际操作时仍需按企业复制为可审计字典项。


class OperationReasonScene(StrEnum):
    """固定的操作原因业务场景。"""

    # 准备 QUOTA_ALLOCATION，作为当前流程的中间状态或输出数据。
    QUOTA_ALLOCATION = "quota_allocation"
    # 准备 QUOTA_RECLAIM，作为当前流程的中间状态或输出数据。
    QUOTA_RECLAIM = "quota_reclaim"
    # 准备 QUOTA_ADJUSTMENT_CREDIT，作为当前流程的中间状态或输出数据。
    QUOTA_ADJUSTMENT_CREDIT = "quota_adjustment_credit"
    # 准备 QUOTA_ADJUSTMENT_DEBIT，作为当前流程的中间状态或输出数据。
    QUOTA_ADJUSTMENT_DEBIT = "quota_adjustment_debit"
    # 准备 QUOTA_GRANT，作为当前流程的中间状态或输出数据。
    QUOTA_GRANT = "quota_grant"
    # 准备 PROJECT_QUOTA_ALLOCATION，作为当前流程的中间状态或输出数据。
    PROJECT_QUOTA_ALLOCATION = "project_quota_allocation"
    # 准备 PROJECT_QUOTA_ADJUSTMENT_CREDIT，作为当前流程的中间状态或输出数据。
    PROJECT_QUOTA_ADJUSTMENT_CREDIT = "project_quota_adjustment_credit"
    # 准备 PROJECT_QUOTA_ADJUSTMENT_DEBIT，作为当前流程的中间状态或输出数据。
    PROJECT_QUOTA_ADJUSTMENT_DEBIT = "project_quota_adjustment_debit"
    # 准备 PROJECT_DEPARTMENT_ALLOCATION，作为当前流程的中间状态或输出数据。
    PROJECT_DEPARTMENT_ALLOCATION = "project_department_allocation"
    # 准备 PROJECT_CLOSE，作为当前流程的中间状态或输出数据。
    PROJECT_CLOSE = "project_close"


# 业务意图：操作原因对自由备注的约束。
class OperationReasonNotePolicy(StrEnum):
    """操作原因对自由备注的约束。"""

    # 准备 OPTIONAL，作为当前流程的中间状态或输出数据。
    OPTIONAL = "optional"
    # 准备 REQUIRED，作为当前流程的中间状态或输出数据。
    REQUIRED = "required"
    # 准备 FORBIDDEN，作为当前流程的中间状态或输出数据。
    FORBIDDEN = "forbidden"


# 业务意图：操作原因字典项状态。
class OperationReasonStatus(StrEnum):
    """操作原因字典项状态。"""

    # 准备 ACTIVE，作为当前流程的中间状态或输出数据。
    ACTIVE = "active"
    # 准备 INACTIVE，作为当前流程的中间状态或输出数据。
    INACTIVE = "inactive"


# 业务意图：Stable machine reasons for access-key terminal actions.
class AccessKeyTerminalReason(StrEnum):
    """Stable machine reasons for access-key terminal actions."""

    # 准备 CLAIM_EXPIRED，作为当前流程的中间状态或输出数据。
    CLAIM_EXPIRED = "claim_expired"
    # 准备 EXTERNAL_OFFBOARD，作为当前流程的中间状态或输出数据。
    EXTERNAL_OFFBOARD = "external_offboard"
    # 准备 PROJECT_CLOSE，作为当前流程的中间状态或输出数据。
    PROJECT_CLOSE = "project_close"


# 业务意图：Stable machine reasons for quota reservation release.
class QuotaReservationReleaseReason(StrEnum):
    """Stable machine reasons for quota reservation release."""

    # 准备 REQUEST_TERMINAL，作为当前流程的中间状态或输出数据。
    REQUEST_TERMINAL = "request_terminal"
    # 准备 RESERVATION_EXPIRED，作为当前流程的中间状态或输出数据。
    RESERVATION_EXPIRED = "reservation_expired"
    # 准备 GATEWAY_NO_USAGE，作为当前流程的中间状态或输出数据。
    GATEWAY_NO_USAGE = "gateway_no_usage"
    # 准备 STREAM_USAGE_MISSING，作为当前流程的中间状态或输出数据。
    STREAM_USAGE_MISSING = "stream_usage_missing"
    # 准备 CLIENT_CANCELLED，作为当前流程的中间状态或输出数据。
    CLIENT_CANCELLED = "client_cancelled"
    # 准备 STREAM_TRANSPORT_FAILED，作为当前流程的中间状态或输出数据。
    STREAM_TRANSPORT_FAILED = "stream_transport_failed"
    # 准备 CONFIRMED_NO_USAGE，作为当前流程的中间状态或输出数据。
    CONFIRMED_NO_USAGE = "confirmed_no_usage"
    # 准备 TTL，作为当前流程的中间状态或输出数据。
    TTL = "ttl"


# 业务意图：稳定的额度台账系统事件码。
class QuotaTransactionEventCode(StrEnum):
    """稳定的额度台账系统事件码。"""

    # 准备 ACCESS_KEY_ISSUANCE，作为当前流程的中间状态或输出数据。
    ACCESS_KEY_ISSUANCE = "access_key_issuance"
    # 准备 ACCESS_KEY_RETURN，作为当前流程的中间状态或输出数据。
    ACCESS_KEY_RETURN = "access_key_return"
    # 准备 OPERATOR_QUOTA_ALLOCATION，作为当前流程的中间状态或输出数据。
    OPERATOR_QUOTA_ALLOCATION = "operator_quota_allocation"
    # 准备 OPERATOR_QUOTA_RECLAIM，作为当前流程的中间状态或输出数据。
    OPERATOR_QUOTA_RECLAIM = "operator_quota_reclaim"
    # 准备 OPERATOR_QUOTA_ADJUSTMENT_CREDIT，作为当前流程的中间状态或输出数据。
    OPERATOR_QUOTA_ADJUSTMENT_CREDIT = "operator_quota_adjustment_credit"
    # 准备 OPERATOR_QUOTA_ADJUSTMENT_DEBIT，作为当前流程的中间状态或输出数据。
    OPERATOR_QUOTA_ADJUSTMENT_DEBIT = "operator_quota_adjustment_debit"
    # 准备 APPROVED_MANUAL_CREDIT，作为当前流程的中间状态或输出数据。
    APPROVED_MANUAL_CREDIT = "approved_manual_credit"
    # 准备 TEMPORARY_DISCOUNT_GRANT，作为当前流程的中间状态或输出数据。
    TEMPORARY_DISCOUNT_GRANT = "temporary_discount_grant"
    # 准备 SERVICE_COMPENSATION_GRANT，作为当前流程的中间状态或输出数据。
    SERVICE_COMPENSATION_GRANT = "service_compensation_grant"
    # 准备 MANUAL_ENTITLEMENT_GRANT，作为当前流程的中间状态或输出数据。
    MANUAL_ENTITLEMENT_GRANT = "manual_entitlement_grant"
    # 准备 PROJECT_ALLOCATION，作为当前流程的中间状态或输出数据。
    PROJECT_ALLOCATION = "project_allocation"
    # 准备 PROJECT_ADJUSTMENT_CREDIT，作为当前流程的中间状态或输出数据。
    PROJECT_ADJUSTMENT_CREDIT = "project_adjustment_credit"
    # 准备 PROJECT_ADJUSTMENT_DEBIT，作为当前流程的中间状态或输出数据。
    PROJECT_ADJUSTMENT_DEBIT = "project_adjustment_debit"
    # 准备 PROJECT_DEPARTMENT_INITIAL，作为当前流程的中间状态或输出数据。
    PROJECT_DEPARTMENT_INITIAL = "project_department_initial"
    # 准备 PROJECT_DEPARTMENT_ALLOCATION，作为当前流程的中间状态或输出数据。
    PROJECT_DEPARTMENT_ALLOCATION = "project_department_allocation"
    # 准备 PROJECT_DEPARTMENT_RECLAIM，作为当前流程的中间状态或输出数据。
    PROJECT_DEPARTMENT_RECLAIM = "project_department_reclaim"
    # 准备 PROJECT_RECLAIM，作为当前流程的中间状态或输出数据。
    PROJECT_RECLAIM = "project_reclaim"
    # 准备 QUOTA_CYCLE_CREDIT，作为当前流程的中间状态或输出数据。
    QUOTA_CYCLE_CREDIT = "quota_cycle_credit"
    # 准备 QUOTA_CYCLE_ALLOCATION，作为当前流程的中间状态或输出数据。
    QUOTA_CYCLE_ALLOCATION = "quota_cycle_allocation"
    # 准备 CYCLE_EXPIRY，作为当前流程的中间状态或输出数据。
    CYCLE_EXPIRY = "cycle_expiry"
    # 准备 CYCLE_POST_CLOSE_RELEASE_EXPIRY，作为当前流程的中间状态或输出数据。
    CYCLE_POST_CLOSE_RELEASE_EXPIRY = "cycle_post_close_release_expiry"
    # 准备 USAGE_SETTLEMENT，作为当前流程的中间状态或输出数据。
    USAGE_SETTLEMENT = "usage_settlement"
    # 准备 LATE_USAGE_SETTLEMENT，作为当前流程的中间状态或输出数据。
    LATE_USAGE_SETTLEMENT = "late_usage_settlement"
    # 准备 USAGE_SETTLEMENT_REVERSAL，作为当前流程的中间状态或输出数据。
    USAGE_SETTLEMENT_REVERSAL = "usage_settlement_reversal"


# 业务意图：额度台账操作者类型。
class QuotaTransactionActorType(StrEnum):
    """额度台账操作者类型。"""

    # 准备 USER，作为当前流程的中间状态或输出数据。
    USER = "user"
    # 准备 SYSTEM，作为当前流程的中间状态或输出数据。
    SYSTEM = "system"
    # 准备 WORKER，作为当前流程的中间状态或输出数据。
    WORKER = "worker"
    # 准备 APPROVAL，作为当前流程的中间状态或输出数据。
    APPROVAL = "approval"


# 业务意图：Business reason that grants new QUOTA-EQ without rewriting usage or cost.
class QuotaGrantKind(StrEnum):
    """Business reason that grants new QUOTA-EQ without rewriting usage or cost."""

    # 准备 TEMPORARY_DISCOUNT，作为当前流程的中间状态或输出数据。
    TEMPORARY_DISCOUNT = "temporary_discount"
    # 准备 SERVICE_COMPENSATION，作为当前流程的中间状态或输出数据。
    SERVICE_COMPENSATION = "service_compensation"
    # 准备 MANUAL_ENTITLEMENT，作为当前流程的中间状态或输出数据。
    MANUAL_ENTITLEMENT = "manual_entitlement"


# 业务意图：新企业初始化使用的不可变操作原因模板。
@dataclass(frozen=True)
class OperationReasonTemplate:
    """新企业初始化使用的不可变操作原因模板。"""

    # 准备 scene，作为当前流程的中间状态或输出数据。
    scene: OperationReasonScene
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 name_zh_cn，作为当前流程的中间状态或输出数据。
    name_zh_cn: str
    # 准备 note_policy，作为当前流程的中间状态或输出数据。
    note_policy: OperationReasonNotePolicy
    # 准备 is_default，作为当前流程的中间状态或输出数据。
    is_default: bool = False
    # 准备 name_en，作为当前流程的中间状态或输出数据。
    name_en: str | None = None
    # 准备 description，作为当前流程的中间状态或输出数据。
    description: str | None = None
    # 准备 sort_order，作为当前流程的中间状态或输出数据。
    sort_order: int = 0


# 业务意图：完成租户、场景、状态与备注校验后的原因快照。
@dataclass(frozen=True)
class ResolvedOperationReason:
    """完成租户、场景、状态与备注校验后的原因快照。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 scene，作为当前流程的中间状态或输出数据。
    scene: OperationReasonScene
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 note，作为当前流程的中间状态或输出数据。
    note: str | None


# 准备 _DEFAULT_REASON_ROWS，作为当前流程的中间状态或输出数据。
_DEFAULT_REASON_ROWS = (
    (OperationReasonScene.QUOTA_ALLOCATION, "budget_distribution", "预算分配", "optional", True),
    (OperationReasonScene.QUOTA_ALLOCATION, "organization_rebalance", "组织额度调配", "optional", False),
    (OperationReasonScene.QUOTA_ALLOCATION, "temporary_support", "临时额度支持", "required", False),
    (OperationReasonScene.QUOTA_RECLAIM, "unused_quota_recovery", "未使用额度回收", "optional", True),
    (OperationReasonScene.QUOTA_RECLAIM, "organization_rebalance", "组织额度调配", "optional", False),
    (OperationReasonScene.QUOTA_RECLAIM, "scope_closed", "组织范围关闭", "required", False),
    (OperationReasonScene.QUOTA_ADJUSTMENT_CREDIT, "manual_correction", "人工账务修正", "required", True),
    (OperationReasonScene.QUOTA_ADJUSTMENT_CREDIT, "approved_top_up", "审批追加额度", "optional", False),
    (OperationReasonScene.QUOTA_ADJUSTMENT_CREDIT, "service_compensation", "服务补偿", "required", False),
    (OperationReasonScene.QUOTA_ADJUSTMENT_DEBIT, "manual_correction", "人工账务修正", "required", True),
    (OperationReasonScene.QUOTA_ADJUSTMENT_DEBIT, "risk_control_deduction", "风控扣减", "required", False),
    (OperationReasonScene.QUOTA_ADJUSTMENT_DEBIT, "duplicate_credit_reversal", "重复入账冲回", "required", False),
    (OperationReasonScene.QUOTA_GRANT, "temporary_discount", "临时折扣增发", "required", True),
    (OperationReasonScene.QUOTA_GRANT, "service_compensation", "服务补偿增发", "required", False),
    (OperationReasonScene.QUOTA_GRANT, "manual_entitlement", "人工权益增发", "required", False),
    (OperationReasonScene.PROJECT_QUOTA_ALLOCATION, "project_initial_funding", "项目初始拨款", "optional", True),
    (OperationReasonScene.PROJECT_QUOTA_ALLOCATION, "project_supplemental_funding", "项目追加拨款", "required", False),
    (OperationReasonScene.PROJECT_QUOTA_ALLOCATION, "project_budget_rebalance", "项目预算调配", "optional", False),
    (OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_CREDIT, "project_budget_increase", "项目预算调增", "optional", True),
    (OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_CREDIT, "project_correction", "项目额度修正", "required", False),
    (OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_DEBIT, "project_budget_reduction", "项目预算调减", "optional", True),
    (OperationReasonScene.PROJECT_QUOTA_ADJUSTMENT_DEBIT, "project_correction", "项目额度修正", "required", False),
    (
        OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION,
        "department_initial_funding",
        "部门初始拨款",
        "optional",
        True,
    ),
    (
        OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION,
        "department_supplemental_funding",
        "部门追加拨款",
        "required",
        False,
    ),
    (OperationReasonScene.PROJECT_DEPARTMENT_ALLOCATION, "department_rebalance", "项目部门间调配", "optional", False),
    (OperationReasonScene.PROJECT_CLOSE, "project_completed", "项目已完成", "optional", True),
    (OperationReasonScene.PROJECT_CLOSE, "project_cancelled", "项目取消", "required", False),
    (OperationReasonScene.PROJECT_CLOSE, "project_merged", "项目合并", "required", False),
    (OperationReasonScene.PROJECT_CLOSE, "project_replaced", "项目被继任项目替代", "required", False),
    (OperationReasonScene.PROJECT_CLOSE, "other", "其他", "required", False),
)

# 模板排序按定义顺序生成，保证初始化后的前端展示顺序稳定。
DEFAULT_OPERATION_REASON_TEMPLATES = tuple(
    OperationReasonTemplate(
        scene=scene,
        code=code,
        name_zh_cn=name,
        note_policy=OperationReasonNotePolicy(note_policy),
        is_default=is_default,
        sort_order=index * 10,
    )
    for index, (scene, code, name, note_policy, is_default) in enumerate(_DEFAULT_REASON_ROWS, start=1)
)


# 业务意图：按 QUOTA-EQ 精度量化金额，并校验零值和负值策略。
def quantize_quota_eq(
    value: Decimal | int | str,
    *,
    allow_zero: bool = True,
    allow_negative: bool = False,
) -> Decimal:
    """按 QUOTA-EQ 精度量化金额，并校验零值和负值策略。"""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 先以字符串构造 Decimal，再按固定 quantum 四舍五入，避免二进制浮点误差。
        amount = Decimal(str(value)).quantize(AMOUNT_QUANTUM, rounding=ROUND_HALF_UP)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (InvalidOperation, ValueError) as exc:
        # 非法金额在契约边界转换为稳定 ValueError。
        raise ValueError("quota_eq amount must be a decimal") from exc
    # 调用方可分别控制零值和负值，统一在这里完成金额边界校验。
    if not amount.is_finite():
        raise ValueError("quota_eq amount must be finite")
    if not allow_zero and amount <= ZERO:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("quota_eq amount must be greater than zero")
    # 根据 amount < ZERO and (not allow_negative) 选择对应业务分支。
    if amount < ZERO and not allow_negative:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("quota_eq amount must not be negative")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return amount


# 业务意图：Stable business error returned by governance services.
class GovernanceError(Exception):
    """Stable business error returned by governance services."""

    # 业务意图：保存稳定错误码、HTTP 状态、重试标记和结构化详情。
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 409,
        retryable: bool = False,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        """保存稳定错误码、HTTP 状态、重试标记和结构化详情。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message)
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.message，作为当前流程的中间状态或输出数据。
        self.message = message
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 准备 self.retryable，作为当前流程的中间状态或输出数据。
        self.retryable = retryable
        # 调用 dict 获取 self.details，供后续业务分支继续处理。
        self.details = dict(details or {})


# 业务意图：描述治理操作的企业、用户、角色和部门范围。
@dataclass(frozen=True)
class GovernancePrincipal:
    """描述治理操作的企业、用户、角色和部门范围。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int | None
    # 准备 role，作为当前流程的中间状态或输出数据。
    role: str
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None = None

    # 业务意图：判断主体是否具备企业级治理操作权限。
    @property
    def is_enterprise_operator(self) -> bool:
        """判断主体是否具备企业级治理操作权限。"""
        # 企业级角色集合集中定义，部门/项目角色不能绕过作用域边界。
        return self.role in {"admin", "enterprise_owner", "finance_admin"}

    # 业务意图：判断主体是否为没有用户 ID 的系统主体。
    @property
    def is_system(self) -> bool:
        """判断主体是否为没有用户 ID 的系统主体。"""
        # 系统主体必须同时没有用户 id 且显式标记为 system。
        return self.user_id is None and self.role == "system"


# 业务意图：描述一次路由后 attempt 级额度预留及其冻结价格。
@dataclass(frozen=True)
class ReservationAuthorization:
    """描述一次路由后 attempt 级额度预留及其冻结价格。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 quota_account_id，作为当前流程的中间状态或输出数据。
    quota_account_id: int
    # 准备 access_key_id，作为当前流程的中间状态或输出数据。
    access_key_id: int
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: Decimal
    # 准备 pricing_rule_id，作为当前流程的中间状态或输出数据。
    pricing_rule_id: int
    # 准备 pricing_rule_checksum，作为当前流程的中间状态或输出数据。
    pricing_rule_checksum: str
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int
    # 准备 requested_collection_id，作为当前流程的中间状态或输出数据。
    requested_collection_id: int
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str
    # 准备 estimate_snapshot，作为当前流程的中间状态或输出数据。
    estimate_snapshot: Mapping[str, Any]
    # 准备 max_billable_attempts，作为当前流程的中间状态或输出数据。
    max_billable_attempts: int
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime
    # 准备 quota_cycle_id，作为当前流程的中间状态或输出数据。
    quota_cycle_id: int | None = None
    # 准备 retry_reservation_policy，作为当前流程的中间状态或输出数据。
    retry_reservation_policy: str = "route_attempt_v1"


# 业务意图：描述一次用量结算、替代结算或完整冲正指令。
@dataclass(frozen=True)
class SettlementInstruction:
    """描述一次用量结算、替代结算或完整冲正指令。"""

    # 准备 reservation_id，作为当前流程的中间状态或输出数据。
    reservation_id: int
    # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
    usage_record_id: int
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: Decimal
    # 准备 final_attempt，作为当前流程的中间状态或输出数据。
    final_attempt: bool
    # 准备 occurred_at，作为当前流程的中间状态或输出数据。
    occurred_at: datetime
    # 准备 accounting_kind，作为当前流程的中间状态或输出数据。
    accounting_kind: str = "usage"
    # 准备 reversal_of_usage_record_id，作为当前流程的中间状态或输出数据。
    reversal_of_usage_record_id: int | None = None


# 业务意图：描述可参与评估豁免分配的单条用量候选事实。
@dataclass(frozen=True)
class ExemptionCandidate:
    """描述可参与评估豁免分配的单条用量候选事实。"""

    # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
    usage_record_id: int
    # 准备 provider_usage_cap_reservation_id，作为当前流程的中间状态或输出数据。
    provider_usage_cap_reservation_id: int
    # 准备 candidate_exempt_quota_eq，作为当前流程的中间状态或输出数据。
    candidate_exempt_quota_eq: Decimal
    # 准备 usage_quota_eq，作为当前流程的中间状态或输出数据。
    usage_quota_eq: Decimal
    # 准备 calculation_snapshot，作为当前流程的中间状态或输出数据。
    calculation_snapshot: Mapping[str, Any]


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AMOUNT_QUANTUM",
    "DEFAULT_OPERATION_REASON_TEMPLATES",
    "ZERO",
    "ExemptionCandidate",
    "GovernanceError",
    "GovernancePrincipal",
    "OperationReasonNotePolicy",
    "OperationReasonScene",
    "OperationReasonStatus",
    "OperationReasonTemplate",
    "QuotaGrantKind",
    "QuotaTransactionActorType",
    "QuotaTransactionEventCode",
    "ReservationAuthorization",
    "ResolvedOperationReason",
    "SettlementInstruction",
    "as_utc",
    "canonical_json",
    "db_time",
    "payload_hash",
    "quantize_quota_eq",
    "utc_now",
]
