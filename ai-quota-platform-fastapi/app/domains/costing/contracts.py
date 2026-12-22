"""Stable contracts and Decimal helpers for the actual-cost domain.

实际成本域的稳定契约与 Decimal 金额工具。

约定金额一律用 Decimal（禁止 float）；结算币/本位币代码为 ISO-4217；
AMOUNT_QUANTUM 为内部最高精度（12 位小数），企业落账精度由 rounding_scale 控制。
"""

# 模块说明：实现 contracts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping, Sequence 依赖，使 contracts 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 dataclass 依赖，使 contracts 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 datetime 依赖，使 contracts 使用标准接口完成其职责
from datetime import datetime

# 装配 ROUND_HALF_UP, Decimal, InvalidOperation 依赖，使 contracts 使用标准接口完成其职责
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# 装配 Enum, StrEnum 依赖，使 contracts 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 Any 依赖，使 contracts 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.utils.canonical_json，避免在本模块复制其规则
from app.utils.canonical_json import canonical_json as canonical_json

# 复用共享边界 app.utils.canonical_json，避免在本模块复制其规则
from app.utils.canonical_json import payload_digest as payload_digest

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import as_utc as as_utc


# 内部最高金额精度：12 位小数；企业落账再用 rounding_scale 二次量化
AMOUNT_QUANTUM = Decimal("0.000000000001")
# 调用 Decimal 获取 ZERO，供后续业务分支继续处理。
ZERO = Decimal("0")


# 业务意图：将输入规范为有限 Decimal。
def decimal_value(
    value: Decimal | int | str,
    field_name: str,
    *,
    nonnegative: bool = True,
    positive: bool = False,
) -> Decimal:
    """
    将输入规范为有限 Decimal。

    默认禁止负数；positive=True 时必须大于 0。

    Args:
        value: 金额或数量原始值。
        field_name: 校验失败时的字段名。
        nonnegative: 是否要求非负。
        positive: 是否要求严格大于 0。

    Returns:
        规范化后的 Decimal。

    Raises:
        ValueError: 无法解析、非有限或违反正负性约束。
    """
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 Decimal 获取 result，供后续业务分支继续处理。
        result = Decimal(str(value))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (InvalidOperation, TypeError, ValueError) as exc:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a decimal") from exc
    # 先拒绝 NaN/Infinity，再应用正负性规则，避免非有限值混入金额计算。
    if not result.is_finite():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be finite")
    # 根据 positive and result <= ZERO 选择对应业务分支。
    if positive and result <= ZERO:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be greater than zero")
    # 根据 nonnegative and result < ZERO 选择对应业务分支。
    if nonnegative and result < ZERO:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must not be negative")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：按域内最高精度（AMOUNT_QUANTUM，12 位）半入量化金额。
def quantize_amount(value: Decimal | int | str) -> Decimal:
    """按域内最高精度（AMOUNT_QUANTUM，12 位）半入量化金额。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return decimal_value(value, "amount").quantize(AMOUNT_QUANTUM, rounding=ROUND_HALF_UP)


# 业务意图：按企业 rounding_scale（0~12）半入量化金额，允许负号（冲正）。
def round_money(value: Decimal | int | str, scale: int) -> Decimal:
    """按企业 rounding_scale（0~12）半入量化金额，允许负号（冲正）。"""
    # scale 是企业落账精度，显式拒绝 bool 和超出内部精度的值。
    if isinstance(scale, bool) or not 0 <= scale <= 12:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("rounding_scale must be between 0 and 12")
    # 调用 scaleb 获取 quantum，供后续业务分支继续处理。
    quantum = Decimal(1).scaleb(-scale)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return decimal_value(value, "money", nonnegative=False).quantize(quantum, rounding=ROUND_HALF_UP)


# 业务意图：Stable error raised by costing services.
class CostingError(RuntimeError):
    """
    Stable error raised by costing services.

    成本域稳定业务错误，携带 code / retryable / status_code / details。
    """

    # 业务意图：初始化错误码、可读消息与 HTTP/重试元数据。
    def __init__(
        self,
        code: str,
        message: str | None = None,
        *,
        retryable: bool = False,
        status_code: int = 409,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        """初始化错误码、可读消息与 HTTP/重试元数据。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(message or code)
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.message，作为当前流程的中间状态或输出数据。
        self.message = message or code
        # 准备 self.retryable，作为当前流程的中间状态或输出数据。
        self.retryable = retryable
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = status_code
        # 调用 dict 获取 self.details，供后续业务分支继续处理。
        self.details = dict(details or {})


# 业务意图：账户成本模式：按量(PAYG)、订阅、零成本。
class CostMode(StrEnum):
    """账户成本模式：按量(PAYG)、订阅、零成本。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 PAYG，作为当前流程的中间状态或输出数据。
    PAYG = "payg"
    # 准备 SUBSCRIPTION，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION = "subscription"
    # 准备 ZERO_COST，作为当前流程的中间状态或输出数据。
    ZERO_COST = "zero_cost"


# 业务意图：实际成本策略：上游维度单价或仅按账单确认。
class PricingStrategy(StrEnum):
    """实际成本策略：上游维度单价或仅按账单确认。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 DIMENSION_RATES，作为当前流程的中间状态或输出数据。
    DIMENSION_RATES = "dimension_rates"
    # 准备 STATEMENT_ONLY，作为当前流程的中间状态或输出数据。
    STATEMENT_ONLY = "statement_only"


# 业务意图：分录方向：debit 增加已确认成本，credit 冲减。
class Direction(StrEnum):
    """分录方向：debit 增加已确认成本，credit 冲减。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 DEBIT，作为当前流程的中间状态或输出数据。
    DEBIT = "debit"
    # 准备 CREDIT，作为当前流程的中间状态或输出数据。
    CREDIT = "credit"

    # 业务意图：方向符号：debit=+1，credit=-1。
    @property
    def sign(self) -> Decimal:
        """方向符号：debit=+1，credit=-1。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Decimal("1") if self is Direction.DEBIT else Decimal("-1")


# 业务意图：成本分录类型（用量计提、订阅分摊/闲置、对账调整、冲正等）。
class EntryType(StrEnum):
    """成本分录类型（用量计提、订阅分摊/闲置、对账调整、冲正等）。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 PAYG_USAGE，作为当前流程的中间状态或输出数据。
    PAYG_USAGE = "payg_usage"
    # 准备 STATEMENT_USAGE，作为当前流程的中间状态或输出数据。
    STATEMENT_USAGE = "statement_usage"
    # 准备 SUBSCRIPTION_ALLOCATION，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_ALLOCATION = "subscription_allocation"
    # 准备 SUBSCRIPTION_IDLE，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_IDLE = "subscription_idle"
    # 准备 ZERO_QUOTA_EQ_UNALLOCATED，作为当前流程的中间状态或输出数据。
    ZERO_QUOTA_EQ_UNALLOCATED = "zero_quota_eq_unallocated"
    # 准备 LATE_ALLOCATION_VARIANCE，作为当前流程的中间状态或输出数据。
    LATE_ALLOCATION_VARIANCE = "late_allocation_variance"
    # 准备 RECONCILIATION_ADJUSTMENT，作为当前流程的中间状态或输出数据。
    RECONCILIATION_ADJUSTMENT = "reconciliation_adjustment"
    # 准备 REVERSAL，作为当前流程的中间状态或输出数据。
    REVERSAL = "reversal"


# 业务意图：稳定的成本事实原因码，不接受企业动态维护。
class UsageCostReasonCode(StrEnum):
    """稳定的成本事实原因码，不接受企业动态维护。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 USAGE_FACT_REVERSAL，作为当前流程的中间状态或输出数据。
    USAGE_FACT_REVERSAL = "usage_fact_reversal"
    # 准备 LATE_USAGE_CORRECTION，作为当前流程的中间状态或输出数据。
    LATE_USAGE_CORRECTION = "late_usage_correction"
    # 准备 LATE_ALLOCATION_CONTROL_TOTAL，作为当前流程的中间状态或输出数据。
    LATE_ALLOCATION_CONTROL_TOTAL = "late_allocation_control_total"
    # 准备 PROVIDER_STATEMENT_DIFFERENCE，作为当前流程的中间状态或输出数据。
    PROVIDER_STATEMENT_DIFFERENCE = "provider_statement_difference"


# 业务意图：对账差异实体分类。
class ReconciliationDifferenceType(StrEnum):
    """对账差异实体分类。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 PAYG_STATEMENT，作为当前流程的中间状态或输出数据。
    PAYG_STATEMENT = "payg_statement"
    # 准备 SUBSCRIPTION_FIXED_FEE，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_FIXED_FEE = "subscription_fixed_fee"
    # 准备 FX，作为当前流程的中间状态或输出数据。
    FX = "fx"
    # 准备 UNALLOCATED，作为当前流程的中间状态或输出数据。
    UNALLOCATED = "unallocated"
    # 准备 OTHER，作为当前流程的中间状态或输出数据。
    OTHER = "other"


# 业务意图：成本写操作主体（企业、用户、角色集合）。
@dataclass(frozen=True)
class CostingPrincipal:
    """成本写操作主体（企业、用户、角色集合）。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int
    # 准备 roles，作为当前流程的中间状态或输出数据。
    roles: frozenset[str]

    # 业务意图：校验主体 ID 为正并将角色规范为 frozenset。
    def __post_init__(self) -> None:
        """校验主体 ID 为正并将角色规范为 frozenset。"""
        # 主体冻结后用于权限判断，角色集合必须不可变且 ID 不能指向虚拟对象。
        if self.enterprise_id <= 0 or self.user_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("principal ids must be positive")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "roles", frozenset(self.roles))

    # 业务意图：是否具备发布/审批类写权限（admin/enterprise_owner/finance_admin）。
    @property
    def can_publish(self) -> bool:
        """是否具备发布/审批类写权限（admin/enterprise_owner/finance_admin）。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bool(self.roles & {"admin", "enterprise_owner", "finance_admin"})

    # 业务意图：是否可创建草稿（发布角色或 operations_admin）。
    @property
    def can_create_draft(self) -> bool:
        """是否可创建草稿（发布角色或 operations_admin）。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.can_publish or "operations_admin" in self.roles


# 业务意图：汇率快照：结算币→本位币的取数结果（含版本与取数时点）。
@dataclass(frozen=True)
class FxSnapshot:
    """
    汇率快照：结算币→本位币的取数结果（含版本与取数时点）。

    金额字段约定：rate 为结算币兑本位币正数汇率；同币种必须 rate=1 且无版本。
    """

    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 rate，作为当前流程的中间状态或输出数据。
    rate: Decimal
    # 准备 rate_version_id，作为当前流程的中间状态或输出数据。
    rate_version_id: int | None
    # 准备 source_type，作为当前流程的中间状态或输出数据。
    source_type: str
    # 准备 selected_at，作为当前流程的中间状态或输出数据。
    selected_at: datetime
    # 准备 reason_code，作为当前流程的中间状态或输出数据。
    reason_code: str = "dispatch_time"

    # 业务意图：校验 ISO 币种、正汇率与同币种特例，并规范 selected_at 为 UTC。
    def __post_init__(self) -> None:
        """校验 ISO 币种、正汇率与同币种特例，并规范 selected_at 为 UTC。"""
        # 调用 upper 获取 settlement，供后续业务分支继续处理。
        settlement = self.settlement_currency.upper()
        # 调用 upper 获取 base，供后续业务分支继续处理。
        base = self.base_currency.upper()
        # 币种只接受 ISO 三字母代码；同币种不应绑定外部 FX 版本。
        if len(settlement) != 3 or len(base) != 3:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("currencies must be ISO-4217 codes")
        # 调用 decimal_value 获取 rate，供后续业务分支继续处理。
        rate = decimal_value(self.rate, "fx_rate", positive=True)
        # 根据 settlement == base and (rate != Decimal('1') or self.rate_version_id is not None) 选择对应业务分支。
        if settlement == base and (rate != Decimal("1") or self.rate_version_id is not None):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("same-currency FX must use rate 1 without a version")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "settlement_currency", settlement)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "base_currency", base)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "rate", rate)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "selected_at", as_utc(self.selected_at))


# 业务意图：维度单价行：某 usage_dimension 的结算币单价与计量单位规模。
@dataclass(frozen=True)
class DimensionRate:
    """
    维度单价行：某 usage_dimension 的结算币单价与计量单位规模。

    金额字段：settlement_unit_rate 为结算币单价；unit_size 为每计价单元的数量规模。
    """

    # 准备 usage_dimension，作为当前流程的中间状态或输出数据。
    usage_dimension: str
    # 准备 quantity_unit，作为当前流程的中间状态或输出数据。
    quantity_unit: str
    # 准备 unit_size，作为当前流程的中间状态或输出数据。
    unit_size: Decimal
    # 准备 settlement_unit_rate，作为当前流程的中间状态或输出数据。
    settlement_unit_rate: Decimal
    # 准备 provider_model_id，作为当前流程的中间状态或输出数据。
    provider_model_id: int | None = None
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str = "standard"

    # 业务意图：规范化 unit_size（正数）与 settlement_unit_rate。
    def __post_init__(self) -> None:
        """规范化 unit_size（正数）与 settlement_unit_rate。"""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "unit_size", decimal_value(self.unit_size, "unit_size", positive=True))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "settlement_unit_rate",
            decimal_value(self.settlement_unit_rate, "settlement_unit_rate"),
        )


# 业务意图：派发时冻结的成本版本快照（模式、策略、费率与订阅费等）。
@dataclass(frozen=True)
class CostVersionSnapshot:
    """
    派发时冻结的成本版本快照（模式、策略、费率与订阅费等）。

    金额字段均为结算币口径，不参与治理 N/Q 计算。
    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 cost_mode，作为当前流程的中间状态或输出数据。
    cost_mode: CostMode
    # 准备 pricing_strategy，作为当前流程的中间状态或输出数据。
    pricing_strategy: PricingStrategy | None
    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str | None
    # 准备 formula_version，作为当前流程的中间状态或输出数据。
    formula_version: str
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: datetime | None = None
    # 准备 minimum_charge，作为当前流程的中间状态或输出数据。
    minimum_charge: Decimal = ZERO
    # 准备 subscription_fee_amount，作为当前流程的中间状态或输出数据。
    subscription_fee_amount: Decimal | None = None
    # 准备 recognition_method，作为当前流程的中间状态或输出数据。
    recognition_method: str | None = None

    # 业务意图：按 cost_mode 校验必填计价字段与生效区间。
    def __post_init__(self) -> None:
        """按 cost_mode 校验必填计价字段与生效区间。"""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "cost_mode", CostMode(self.cost_mode))
        # 生效区间和成本模式决定其余字段是否必须存在，先规范枚举和时间。
        if self.pricing_strategy is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "pricing_strategy", PricingStrategy(self.pricing_strategy))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "effective_from", as_utc(self.effective_from))
        # 根据 self.effective_to is not None 选择对应业务分支。
        if self.effective_to is not None:
            # 调用 as_utc 获取 effective_to，供后续业务分支继续处理。
            effective_to = as_utc(self.effective_to)
            # 根据 effective_to <= self.effective_from 选择对应业务分支。
            if effective_to <= self.effective_from:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("cost version effective interval is invalid")
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "effective_to", effective_to)
        # 遍历 ('minimum_charge', 'subscription_fee_amount')，逐项执行当前集合的处理逻辑。
        for name in (
            "minimum_charge",
            "subscription_fee_amount",
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # 可选金额统一转 Decimal，保持快照的比较和 checksum 稳定。
            if value is not None:
                # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                object.__setattr__(self, name, decimal_value(value, name))
        # 根据 self.cost_mode is CostMode.PAYG 选择对应业务分支。
        if self.cost_mode is CostMode.PAYG:
            # PAYG 必须有维度/账单策略和结算币种。
            if self.pricing_strategy is None or self.settlement_currency is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("PAYG cost version requires pricing strategy and currency")
        # 根据 self.cost_mode is CostMode.SUBSCRIPTION 选择对应业务分支。
        elif self.cost_mode is CostMode.SUBSCRIPTION:
            # 订阅模式必须冻结固定订阅费及其结算币种。
            if self.subscription_fee_amount is None or self.settlement_currency is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("subscription cost version is incomplete")
        # 根据 self.pricing_strategy is not None or self.settlement_currency is not None 选择对应业务分支。
        elif self.pricing_strategy is not None or self.settlement_currency is not None:
            # zero_cost 不允许残留会让下游误判为可计费的字段。
            raise ValueError("zero-cost version cannot contain pricing or currency")


# 业务意图：会计域 usage_valued 事件：驱动 PAYG 计提或冲正的不可变输入。
@dataclass(frozen=True)
class UsageValuedEvent:
    """
    会计域 usage_valued 事件：驱动 PAYG 计提或冲正的不可变输入。

    金额：quota_eq_amount 为会计 QUOTA-EQ 口径，非结算币。
    """

    # 准备 event_id，作为当前流程的中间状态或输出数据。
    event_id: str
    # 准备 payload_hash，作为当前流程的中间状态或输出数据。
    payload_hash: str
    # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
    usage_record_id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 provider_attempt_id，作为当前流程的中间状态或输出数据。
    provider_attempt_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 accounting_kind，作为当前流程的中间状态或输出数据。
    accounting_kind: str
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: Decimal
    # 准备 normalized_quantities，作为当前流程的中间状态或输出数据。
    normalized_quantities: Mapping[str, Decimal]
    # 准备 accounted_at，作为当前流程的中间状态或输出数据。
    accounted_at: datetime
    # 准备 correction_group_key，作为当前流程的中间状态或输出数据。
    correction_group_key: str | None = None

    # 业务意图：校验 accounting_kind 并规范化数量与时间。
    def __post_init__(self) -> None:
        """校验 accounting_kind 并规范化数量与时间。"""
        # reversal/usage/replacement 共享事件结构，方向由 kind 派生而不是由调用方传入。
        if self.accounting_kind not in {"usage", "reversal", "replacement"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("invalid accounting_kind")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "quota_eq_amount", decimal_value(self.quota_eq_amount, "quota_eq_amount"))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "normalized_quantities",
            {
                str(name): decimal_value(value, f"normalized_quantities.{name}")
                for name, value in self.normalized_quantities.items()
            },
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "accounted_at", as_utc(self.accounted_at))

    # 业务意图：由 accounting_kind 推导分录方向（reversal→credit，其它→debit）。
    @property
    def direction(self) -> Direction:
        """由 accounting_kind 推导分录方向（reversal→credit，其它→debit）。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Direction.CREDIT if self.accounting_kind == "reversal" else Direction.DEBIT

    # 业务意图：从 outbox payload 构造 UsageValuedEvent（合并 additional_quantities）。
    @classmethod
    def from_outbox(
        cls,
        event_id: str,
        payload_hash: str,
        payload: Mapping[str, Any],
    ) -> UsageValuedEvent:
        """从 outbox payload 构造 UsageValuedEvent（合并 additional_quantities）。"""
        # 调用 dict 获取 normalized，供后续业务分支继续处理。
        normalized = dict(payload.get("normalized_quantity_snapshot") or {})
        # 调用 dict 获取 additional，供后续业务分支继续处理。
        additional = dict(normalized.pop("additional_quantities", {}) or {})
        # total_tokens 是已计价明细之和，不能再次作为独立计费维度。
        normalized.pop("total_tokens", None)
        # 准备 quantities，作为当前流程的中间状态或输出数据。
        quantities = {**normalized, **additional}
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            event_id=event_id,
            payload_hash=payload_hash,
            usage_record_id=int(payload["usage_record_id"]),
            enterprise_id=int(payload["enterprise_id"]),
            request_id=str(payload["request_id"]),
            provider_attempt_id=int(payload["provider_attempt_id"]),
            provider_account_id=int(payload["provider_account_id"]),
            accounting_kind=str(payload["accounting_kind"]),
            quota_eq_amount=Decimal(str(payload["quota_eq_amount"])),
            normalized_quantities={key: Decimal(str(value)) for key, value in quantities.items()},
            accounted_at=datetime.fromisoformat(str(payload["accounted_at"]))
            if isinstance(payload["accounted_at"], str)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else payload["accounted_at"],
            correction_group_key=payload.get("correction_group_key"),
        )


# 业务意图：待持久化的不可变成本分录草稿。
@dataclass(frozen=True)
class CostEntryDraft:
    """
    待持久化的不可变成本分录草稿。

    金额约定：settlement_amount 为结算币；base_amount 为本位币；二者精度在写入前已 round。
    """

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 entry_type，作为当前流程的中间状态或输出数据。
    entry_type: EntryType
    # 准备 direction，作为当前流程的中间状态或输出数据。
    direction: Direction
    # 准备 settlement_amount，作为当前流程的中间状态或输出数据。
    settlement_amount: Decimal
    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str
    # 准备 fx，作为当前流程的中间状态或输出数据。
    fx: FxSnapshot
    # 准备 base_amount，作为当前流程的中间状态或输出数据。
    base_amount: Decimal
    # 准备 base_currency，作为当前流程的中间状态或输出数据。
    base_currency: str
    # 准备 calculation_snapshot，作为当前流程的中间状态或输出数据。
    calculation_snapshot: Mapping[str, Any]
    # 准备 recognition_basis，作为当前流程的中间状态或输出数据。
    recognition_basis: str
    # 准备 occurred_at，作为当前流程的中间状态或输出数据。
    occurred_at: datetime
    # 准备 idempotency_key，作为当前流程的中间状态或输出数据。
    idempotency_key: str
    # 准备 payload_hash，作为当前流程的中间状态或输出数据。
    payload_hash: str
    # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
    usage_record_id: int | None = None
    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int | None = None
    # 准备 subscription_cycle_id，作为当前流程的中间状态或输出数据。
    subscription_cycle_id: int | None = None
    # 准备 subscription_cost_period_id，作为当前流程的中间状态或输出数据。
    subscription_cost_period_id: int | None = None
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: Decimal | None = None
    # 准备 source_statement_item_id，作为当前流程的中间状态或输出数据。
    source_statement_item_id: int | None = None
    # 准备 reversal_of_id，作为当前流程的中间状态或输出数据。
    reversal_of_id: int | None = None
    # 准备 reason_code，作为当前流程的中间状态或输出数据。
    reason_code: str | None = None
    # 准备 approved_by_user_id，作为当前流程的中间状态或输出数据。
    approved_by_user_id: int | None = None

    # 业务意图：规范化枚举、金额与 occurred_at。
    def __post_init__(self) -> None:
        """规范化枚举、金额与 occurred_at。"""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "entry_type", EntryType(self.entry_type))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "direction", Direction(self.direction))
        # 遍历 ('settlement_amount', 'base_amount', 'quota_eq_amount')，逐项执行当前集合的处理逻辑。
        for name in ("settlement_amount", "base_amount", "quota_eq_amount"):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # 冲正允许负 signed direction，但各金额字段本身仍按非负 Decimal 规范化。
            if value is not None:
                # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                object.__setattr__(self, name, decimal_value(value, name))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "occurred_at", as_utc(self.occurred_at))

    # 业务意图：带方向符号的本位币金额（credit 为负）。
    @property
    def signed_base_amount(self) -> Decimal:
        """带方向符号的本位币金额（credit 为负）。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.direction.sign * self.base_amount


# 业务意图：订阅关账用的用量贡献（按 usage_record_id 排序分摊）。
@dataclass(frozen=True)
class SubscriptionUsage:
    """订阅关账用的用量贡献（按 usage_record_id 排序分摊）。"""

    # 准备 usage_record_id，作为当前流程的中间状态或输出数据。
    usage_record_id: int
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: Decimal
    # 准备 occurred_at，作为当前流程的中间状态或输出数据。
    occurred_at: datetime
    # 准备 accounting_kind，作为当前流程的中间状态或输出数据。
    accounting_kind: str = "usage"
    # 准备 original_allocation_entry_id，作为当前流程的中间状态或输出数据。
    original_allocation_entry_id: int | None = None
    # 准备 original_allocated_base_amount，作为当前流程的中间状态或输出数据。
    original_allocated_base_amount: Decimal | None = None

    # 业务意图：reversal 将 quota_eq 取负；规范化时间。
    def __post_init__(self) -> None:
        """reversal 将 quota_eq 取负；规范化时间。"""
        # 调用 decimal_value 获取 amount，供后续业务分支继续处理。
        amount = decimal_value(self.quota_eq_amount, "quota_eq_amount")
        # 根据 self.accounting_kind == 'reversal' 选择对应业务分支。
        if self.accounting_kind == "reversal":
            # 订阅冲正以负 quota_eq 参与分摊控制合计，usage/replacement 保持正数。
            amount = -amount
        # 根据 self.accounting_kind not in {'usage', 'replacement'} 选择对应业务分支。
        elif self.accounting_kind not in {"usage", "replacement"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("invalid subscription accounting kind")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "quota_eq_amount", amount)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "occurred_at", as_utc(self.occurred_at))


# 业务意图：订阅分摊结果：分录集合与控制合计。
@dataclass(frozen=True)
class SubscriptionAllocationResult:
    """订阅分摊结果：分录集合与控制合计。"""

    # 准备 entries，作为当前流程的中间状态或输出数据。
    entries: tuple[CostEntryDraft, ...]
    # 准备 total_usage_quota_eq，作为当前流程的中间状态或输出数据。
    total_usage_quota_eq: Decimal
    # 准备 allocated_base_cost，作为当前流程的中间状态或输出数据。
    allocated_base_cost: Decimal
    # 准备 idle_base_cost，作为当前流程的中间状态或输出数据。
    idle_base_cost: Decimal
    # 准备 recognition_base_amount，作为当前流程的中间状态或输出数据。
    recognition_base_amount: Decimal

    # 业务意图：分录 signed_base_amount 合计。
    @property
    def net_base_cost(self) -> Decimal:
        """分录 signed_base_amount 合计。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sum((entry.signed_base_amount for entry in self.entries), ZERO)


# 业务意图：关账单元引用：billing_cycle 或 cost_period。
@dataclass(frozen=True)
class CloseUnitRef:
    """关账单元引用：billing_cycle 或 cost_period。"""

    # 准备 kind，作为当前流程的中间状态或输出数据。
    kind: str
    # 准备 unit_id，作为当前流程的中间状态或输出数据。
    unit_id: int

    # 业务意图：校验 kind 与正整数 unit_id。
    def __post_init__(self) -> None:
        """校验 kind 与正整数 unit_id。"""
        # 根据 self.kind not in {'billing_cycle', 'cost_period'} 选择对应业务分支。
        if self.kind not in {"billing_cycle", "cost_period"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("close unit kind is invalid")
        # 根据 isinstance(self.unit_id, bool) or not isinstance(self.unit_id, int) or self.unit_… 选择对应业务分支。
        if isinstance(self.unit_id, bool) or not isinstance(self.unit_id, int) or self.unit_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("close unit id must be positive")

    # 业务意图：构造计费周期关账引用。
    @classmethod
    def billing_cycle(cls, unit_id: int) -> CloseUnitRef:
        """构造计费周期关账引用。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls("billing_cycle", unit_id)

    # 业务意图：构造成本确认期间关账引用。
    @classmethod
    def cost_period(cls, unit_id: int) -> CloseUnitRef:
        """构造成本确认期间关账引用。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls("cost_period", unit_id)


# 业务意图：关账运行时状态：识别金额、汇率冻结、用量水位与游标。
@dataclass(frozen=True)
class SubscriptionCloseUnit:
    """关账运行时状态：识别金额、汇率冻结、用量水位与游标。"""

    # 准备 unit_id，作为当前流程的中间状态或输出数据。
    unit_id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 cost_version_id，作为当前流程的中间状态或输出数据。
    cost_version_id: int
    # 准备 subscription_cycle_id，作为当前流程的中间状态或输出数据。
    subscription_cycle_id: int
    # 准备 subscription_cost_period_id，作为当前流程的中间状态或输出数据。
    subscription_cost_period_id: int | None
    # 准备 recognition_base_amount，作为当前流程的中间状态或输出数据。
    recognition_base_amount: Decimal
    # 准备 settlement_currency，作为当前流程的中间状态或输出数据。
    settlement_currency: str
    # 准备 fx，作为当前流程的中间状态或输出数据。
    fx: FxSnapshot
    # 准备 rounding_scale，作为当前流程的中间状态或输出数据。
    rounding_scale: int
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    unit_ref: CloseUnitRef
    # 准备 close_usage_cutoff_id，作为当前流程的中间状态或输出数据。
    close_usage_cutoff_id: int | None = None
    # 准备 close_cursor_usage_record_id，作为当前流程的中间状态或输出数据。
    close_cursor_usage_record_id: int | None = None
    # 准备 total_usage_quota_eq，作为当前流程的中间状态或输出数据。
    total_usage_quota_eq: Decimal = ZERO
    # 准备 eligible_usage_count，作为当前流程的中间状态或输出数据。
    eligible_usage_count: int = 0
    # 准备 last_usage_record_id，作为当前流程的中间状态或输出数据。
    last_usage_record_id: int | None = None
    # 准备 allocated_base_cost，作为当前流程的中间状态或输出数据。
    allocated_base_cost: Decimal = ZERO
    # 准备 unresolved_attempt_count，作为当前流程的中间状态或输出数据。
    unresolved_attempt_count: int = 0
    # 准备 recognition_settlement_amount，作为当前流程的中间状态或输出数据。
    recognition_settlement_amount: Decimal | None = None

    # 业务意图：确保 unit_ref 与订阅身份一致。
    def __post_init__(self) -> None:
        """确保 unit_ref 与订阅身份一致。"""
        # 调用 CloseUnitRef 获取 expected，供后续业务分支继续处理。
        expected = CloseUnitRef(
            "cost_period" if self.subscription_cost_period_id is not None else "billing_cycle",
            self.unit_id,
        )
        if self.unit_ref != expected:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("close unit reference does not match subscription identity")


# 业务意图：单批关账处理结果（状态、游标、写出分录）。
@dataclass(frozen=True)
class SubscriptionCloseBatchResult:
    """单批关账处理结果（状态、游标、写出分录）。"""

    # 准备 unit_id，作为当前流程的中间状态或输出数据。
    unit_id: int
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 processed，作为当前流程的中间状态或输出数据。
    processed: int
    # 准备 cursor，作为当前流程的中间状态或输出数据。
    cursor: int | None
    # 准备 entries，作为当前流程的中间状态或输出数据。
    entries: tuple[CostEntryDraft, ...]
    # 准备 replayed，作为当前流程的中间状态或输出数据。
    replayed: bool = False


# 业务意图：订阅费用确认期间及其本位币确认额。
@dataclass(frozen=True)
class RecognitionPeriod:
    """订阅费用确认期间及其本位币确认额。"""

    # 准备 period_no，作为当前流程的中间状态或输出数据。
    period_no: int
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: datetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: datetime
    # 准备 recognition_base_amount，作为当前流程的中间状态或输出数据。
    recognition_base_amount: Decimal
    # 准备 calculation_snapshot，作为当前流程的中间状态或输出数据。
    calculation_snapshot: Mapping[str, Any]


# 业务意图：计费周期边界（cycle_no + [start, end)）。
@dataclass(frozen=True)
class BillingCycleBoundary:
    """计费周期边界（cycle_no + [start, end)）。"""

    # 准备 cycle_no，作为当前流程的中间状态或输出数据。
    cycle_no: int
    # 准备 period_start，作为当前流程的中间状态或输出数据。
    period_start: datetime
    # 准备 period_end，作为当前流程的中间状态或输出数据。
    period_end: datetime


# 业务意图：账单匹配结果：确认额与可选净差异调整分录。
@dataclass(frozen=True)
class StatementMatchResult:
    """账单匹配结果：确认额与可选净差异调整分录。"""

    # 准备 matched_amount，作为当前流程的中间状态或输出数据。
    matched_amount: Decimal
    # 准备 confirmed_base_amount，作为当前流程的中间状态或输出数据。
    confirmed_base_amount: Decimal
    # 准备 adjustment，作为当前流程的中间状态或输出数据。
    adjustment: CostEntryDraft | None
    # 准备 allocation_scope，作为当前流程的中间状态或输出数据。
    allocation_scope: str


# 业务意图：汇总分录草稿的 signed_base_amount。
def sum_signed(entries: Sequence[CostEntryDraft]) -> Decimal:
    """汇总分录草稿的 signed_base_amount。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return sum((entry.signed_base_amount for entry in entries), ZERO)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "AMOUNT_QUANTUM",
    "ZERO",
    "BillingCycleBoundary",
    "CloseUnitRef",
    "CostEntryDraft",
    "CostMode",
    "CostVersionSnapshot",
    "CostingError",
    "CostingPrincipal",
    "DimensionRate",
    "Direction",
    "EntryType",
    "FxSnapshot",
    "PricingStrategy",
    "RecognitionPeriod",
    "ReconciliationDifferenceType",
    "StatementMatchResult",
    "SubscriptionAllocationResult",
    "SubscriptionCloseBatchResult",
    "SubscriptionCloseUnit",
    "SubscriptionUsage",
    "UsageCostReasonCode",
    "UsageValuedEvent",
    "as_utc",
    "canonical_json",
    "decimal_value",
    "payload_digest",
    "quantize_amount",
    "round_money",
    "sum_signed",
]
