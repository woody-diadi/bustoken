"""Frozen governance-pricing contracts for PAYG and subscription rules.

The contracts in this module describe governance usage only. Provider bills and
procurement costs remain independent evidence in the costing domain.
"""

# 模块说明：实现 pricing_contracts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 计费 DTO 通过不可变 dataclass 与 Decimal 保持快照隔离和精确金额运算。
from collections.abc import Mapping

# 装配 dataclass, field 依赖，使 pricing_contracts 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 datetime 依赖，使 pricing_contracts 使用标准接口完成其职责
from datetime import datetime

# 装配 ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP, Decimal, localcontext 依赖，使 pricing_contracts 使用标准接口完成其职责
from decimal import (
    ROUND_DOWN,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
    Decimal,
    localcontext,
)

# 装配 Enum, StrEnum 依赖，使 pricing_contracts 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 MappingProxyType 依赖，使 pricing_contracts 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any 依赖，使 pricing_contracts 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    canonical_digest,
    decimal_value,
    positive_int,
    safe_snapshot,
    sha256_hex,
    utc_datetime,
)

# 日历解析使用与管理端相同的严格契约，恢复快照不能接受已移除的标量格式。
from app.domains.accounting.pricing_calendar import ValidatedCalendar, calendar_json


# 调用 Decimal 获取 ZERO，供后续业务分支继续处理。
ZERO = Decimal("0")
# 准备 SUPPORTED_ROUNDING，作为当前流程的中间状态或输出数据。
SUPPORTED_ROUNDING = {
    "ROUND_DOWN": ROUND_DOWN,
    "ROUND_HALF_EVEN": ROUND_HALF_EVEN,
    "ROUND_HALF_UP": ROUND_HALF_UP,
    "ROUND_UP": ROUND_UP,
}
# 调用 frozenset 获取 FORBIDDEN_PAYG_DIMENSIONS，供后续业务分支继续处理。
FORBIDDEN_PAYG_DIMENSIONS = frozenset({"per_request", "total_tokens"})


# 业务意图：Stable failure raised while validating or evaluating a pricing rule.
class GovernancePricingError(RuntimeError):
    """Stable failure raised while validating or evaluating a pricing rule."""

    # 业务意图：Store a machine-readable code and optional structured details.
    def __init__(self, code: str, *, details: Mapping[str, Any] | None = None) -> None:
        """Store a machine-readable code and optional structured details."""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 调用 dict 获取 self.details，供后续业务分支继续处理。
        self.details = dict(details or {})
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code)


# 业务意图：Supported provider-native governance pricing modes.
class GovernancePricingMode(StrEnum):
    """Supported provider-native governance pricing modes."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 pricing_contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 PAYG，作为当前流程的中间状态或输出数据。
    PAYG = "payg"
    # 准备 EXEMPT，作为当前流程的中间状态或输出数据。
    EXEMPT = "exempt"


# 业务意图：Whole-rule resolution scopes in descending priority order.
class PricingRuleScope(StrEnum):
    """Whole-rule resolution scopes in descending priority order."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 pricing_contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 ACCOUNT_CONTRACT，作为当前流程的中间状态或输出数据。
    ACCOUNT_CONTRACT = "account_contract"
    # 准备 PROVIDER_DEFAULT，作为当前流程的中间状态或输出数据。
    PROVIDER_DEFAULT = "provider_default"


# 业务意图：Native governance unit family.
class NativeUnitKind(StrEnum):
    """Native governance unit family."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 pricing_contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 CURRENCY，作为当前流程的中间状态或输出数据。
    CURRENCY = "currency"
    # 准备 NONE，作为当前流程的中间状态或输出数据。
    NONE = "none"


# 业务意图：Boundary at which native arithmetic is rounded before final Q rounding.
class RoundingScope(StrEnum):
    """Boundary at which native arithmetic is rounded before final Q rounding."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 pricing_contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 COMPONENT，作为当前流程的中间状态或输出数据。
    COMPONENT = "component"
    # 准备 NATIVE_TOTAL，作为当前流程的中间状态或输出数据。
    NATIVE_TOTAL = "native_total"
    # 准备 QUOTA_EQ_TOTAL，作为当前流程的中间状态或输出数据。
    QUOTA_EQ_TOTAL = "quota_eq_total"


# 业务意图：Whether a model price is a list price or an already-discounted contract price.


# 业务意图：Return the Decimal quantum for a configured non-negative scale.
def _quantum(scale: int) -> Decimal:
    """Return the Decimal quantum for a configured non-negative scale."""
    # scale 是规则的一部分，限制在 0-18 以避免异常精度和超大量级。
    if isinstance(scale, bool) or not isinstance(scale, int) or not 0 <= scale <= 18:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("scale must be an integer between 0 and 18")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return Decimal(1).scaleb(-scale)


# 业务意图：Quantize one finite Decimal using the frozen rule configuration.
def _quantize(value: Decimal, scale: int, rounding_mode: str) -> Decimal:
    """Quantize one finite Decimal using the frozen rule configuration."""
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 只允许发布时支持的舍入模式，未知值不能静默采用 Decimal 默认值。
        rounding = SUPPORTED_ROUNDING[rounding_mode]
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except KeyError:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("rounding_mode is unsupported") from None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with localcontext() as context:
        # 局部高精度上下文只服务当前量化，不改变全局 Decimal 配置。
        context.prec = 64
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.quantize(_quantum(scale), rounding=rounding)


# 业务意图：Provider-billable quantities, kept separate from analytical token totals.
@dataclass(frozen=True)
class BillableUsageSnapshot:
    """Provider-billable quantities, kept separate from analytical token totals."""

    # 准备 quantities，作为当前流程的中间状态或输出数据。
    quantities: Mapping[str, Decimal]
    # 调用 field 获取 evidence，供后续业务分支继续处理。
    evidence: Mapping[str, Any] = field(default_factory=dict)

    # 业务意图：Validate dimensions and reject aggregate or generic request quantities.
    def __post_init__(self) -> None:
        """Validate dimensions and reject aggregate or generic request quantities."""
        # 准备 normalized，作为当前流程的中间状态或输出数据。
        normalized: dict[str, Decimal] = {}
        # 每个 provider 可计费维度都转成非负 Decimal，并排除分析聚合维度。
        for dimension, value in self.quantities.items():
            # 空维度名无法映射费率；per_request/total_tokens 不属于 PAYG 行。
            if not isinstance(dimension, str) or not dimension:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("billable dimension must be a non-empty string")
            # 根据 dimension in FORBIDDEN_PAYG_DIMENSIONS 选择对应业务分支。
            if dimension in FORBIDDEN_PAYG_DIMENSIONS:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{dimension} is not a PAYG billable dimension")
            # 调用 decimal_value 获取 normalized[dimension]，供后续业务分支继续处理。
            normalized[dimension] = decimal_value(
                value,
                f"billable_quantities.{dimension}",
                nonnegative=True,
            )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "quantities", MappingProxyType(normalized))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "evidence",
            safe_snapshot(self.evidence, field_name="billable_usage_evidence"),
        )

    # 业务意图：Serialize billable quantities and their upstream evidence.
    def to_json(self) -> dict[str, Any]:
        """Serialize billable quantities and their upstream evidence."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "quantities": {name: format(value, "f") for name, value in self.quantities.items()},
            "evidence": dict(self.evidence),
        }


# 业务意图：One provider-native PAYG dimension price frozen with a published rule.
@dataclass(frozen=True)
class NativeDimensionRateSnapshot:
    """One provider-native PAYG dimension price frozen with a published rule."""

    # 准备 usage_dimension，作为当前流程的中间状态或输出数据。
    usage_dimension: str
    # 准备 quantity_unit，作为当前流程的中间状态或输出数据。
    quantity_unit: str
    # 准备 unit_size，作为当前流程的中间状态或输出数据。
    unit_size: Decimal
    # 准备 native_unit_rate，作为当前流程的中间状态或输出数据。
    native_unit_rate: Decimal
    # 准备 collection_id，作为当前流程的中间状态或输出数据。
    collection_id: int
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str = "default"
    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int | None = None
    # 调用 field 获取 price_metadata，供后续业务分支继续处理。
    price_metadata: Mapping[str, Any] = field(default_factory=dict)

    # 业务意图：Validate positive units, non-negative prices, and PAYG dimensions.
    def __post_init__(self) -> None:
        """Validate positive units, non-negative prices, and PAYG dimensions."""
        # PAYG 只接受具体 usage dimension，单位/服务层级为空时无法选择费率。
        if not self.usage_dimension or self.usage_dimension in FORBIDDEN_PAYG_DIMENSIONS:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage_dimension is not allowed for PAYG")
        # 根据 not self.quantity_unit or not self.service_tier 选择对应业务分支。
        if not self.quantity_unit or not self.service_tier:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("quantity_unit and service_tier are required")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        # 费率行 id 在恢复数据库快照时可选，但存在时必须是正整数。
        if self.id is not None:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.id, "price_rate_line_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.collection_id, "collection_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "unit_size",
            decimal_value(self.unit_size, "unit_size", positive=True),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "native_unit_rate",
            decimal_value(self.native_unit_rate, "native_unit_rate", nonnegative=True),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "price_metadata",
            safe_snapshot(self.price_metadata, field_name="price_metadata"),
        )

    # 业务意图：Serialize a frozen dimension price.
    def to_json(self) -> dict[str, Any]:
        """Serialize a frozen dimension price."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "usage_dimension": self.usage_dimension,
            "quantity_unit": self.quantity_unit,
            "unit_size": format(self.unit_size, "f"),
            "native_unit_rate": format(self.native_unit_rate, "f"),
            "collection_id": self.collection_id,
            "service_tier": self.service_tier,
            "price_metadata": dict(self.price_metadata),
        }

    # 业务意图：Restore one immutable dimension price from a dispatched snapshot.
    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> NativeDimensionRateSnapshot:
        """Restore one immutable dimension price from a dispatched snapshot."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            id=(int(value["id"]) if value.get("id") is not None else None),
            usage_dimension=str(value["usage_dimension"]),
            quantity_unit=str(value["quantity_unit"]),
            unit_size=Decimal(str(value["unit_size"])),
            native_unit_rate=Decimal(str(value["native_unit_rate"])),
            collection_id=int(value["collection_id"]),
            service_tier=str(value.get("service_tier") or "default"),
            price_metadata=dict(value.get("price_metadata") or {}),
        )


# 业务意图：Provider-supported recurring peak/off-peak price version frozen with a rule.
@dataclass(frozen=True)
class ActualBillingEvidence:
    """Independent provider bill value that never participates in governance Q."""

    # 准备 amount，作为当前流程的中间状态或输出数据。
    amount: Decimal
    # 准备 currency，作为当前流程的中间状态或输出数据。
    currency: str
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: str
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 准备 source_reference，作为当前流程的中间状态或输出数据。
    source_reference: str | None = None

    # 业务意图：Validate a non-negative actual bill in an ISO currency.
    def __post_init__(self) -> None:
        """Validate a non-negative actual bill in an ISO currency."""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "amount", decimal_value(self.amount, "billing_amount", nonnegative=True))
        # 调用 upper 获取 currency，供后续业务分支继续处理。
        currency = self.currency.upper()
        # provider 成本证据使用三位字母货币码，统一转大写保存。
        if len(currency) != 3 or not currency.isalpha():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("billing currency must be an ISO-4217 code")
        # source 是独立账单证据的审计来源，不能为空。
        if not self.source:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("billing source is required")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "currency", currency)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "observed_at", utc_datetime(self.observed_at, "observed_at"))

    # 业务意图：Serialize independent cost evidence without turning it into governance input.
    def to_json(self) -> dict[str, Any]:
        """Serialize independent cost evidence without turning it into governance input."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "amount": format(self.amount, "f"),
            "currency": self.currency,
            "source": self.source,
            "observed_at": self.observed_at.isoformat(),
            "source_reference": self.source_reference,
        }


# 业务意图：Immutable original-price or explicitly exempt request pricing.
@dataclass(frozen=True)
class GovernancePricingRuleSnapshot:
    """Immutable original-price or explicitly exempt request pricing."""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 scope_type，作为当前流程的中间状态或输出数据。
    scope_type: PricingRuleScope
    # 准备 version_no，作为当前流程的中间状态或输出数据。
    version_no: int
    # 准备 pricing_mode，作为当前流程的中间状态或输出数据。
    pricing_mode: GovernancePricingMode
    # 准备 native_unit_kind，作为当前流程的中间状态或输出数据。
    native_unit_kind: NativeUnitKind
    # 准备 native_unit_code，作为当前流程的中间状态或输出数据。
    native_unit_code: str
    # 准备 native_to_quota_eq_rate，作为当前流程的中间状态或输出数据。
    native_to_quota_eq_rate: Decimal
    # 准备 effective_from，作为当前流程的中间状态或输出数据。
    effective_from: datetime
    # 准备 checksum，作为当前流程的中间状态或输出数据。
    checksum: str
    # 准备 formula_version，作为当前流程的中间状态或输出数据。
    formula_version: str = "quota-eq-native-v1"
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int | None = None
    # 准备 effective_to，作为当前流程的中间状态或输出数据。
    effective_to: datetime | None = None
    # 准备 upstream_billing_multiplier，作为当前流程的中间状态或输出数据。
    upstream_billing_multiplier: Decimal | None = None
    # 准备 minimum_native_charge，作为当前流程的中间状态或输出数据。
    minimum_native_charge: Decimal = ZERO
    # 准备 native_scale，作为当前流程的中间状态或输出数据。
    native_scale: int = 12
    # 准备 quota_eq_scale，作为当前流程的中间状态或输出数据。
    quota_eq_scale: int = 12
    # 准备 rounding_mode，作为当前流程的中间状态或输出数据。
    rounding_mode: str = "ROUND_HALF_UP"
    # 准备 rounding_scope，作为当前流程的中间状态或输出数据。
    rounding_scope: RoundingScope = RoundingScope.QUOTA_EQ_TOTAL
    # 调用 Decimal 获取 absolute_tolerance，供后续业务分支继续处理。
    absolute_tolerance: Decimal = Decimal("0.000000000001")
    # 准备 rate_lines，作为当前流程的中间状态或输出数据。
    rate_lines: tuple[NativeDimensionRateSnapshot, ...] = ()
    # Calendar and catalog evidence are frozen with the logical request.
    tier_pricing: Mapping[str, Any] = field(default_factory=dict)
    # 经 field 取得 payg_schedule，供 pricing_contracts 后续步骤使用
    payg_schedule: Mapping[str, Any] = field(default_factory=dict)
    # 经 field 取得 catalog_snapshot，供 pricing_contracts 后续步骤使用
    catalog_snapshot: Mapping[str, Any] = field(default_factory=dict)
    # 经 field 取得 supplier_rule_snapshot，供 pricing_contracts 后续步骤使用
    supplier_rule_snapshot: Mapping[str, Any] = field(default_factory=dict)
    # 已校验日历及其嵌套数据不可变，当前请求内的规则替换可直接复用。
    _validated_schedule: ValidatedCalendar = field(init=False, repr=False, compare=False)

    # 业务意图：Validate scope, immutable interval, Decimal policy, and mode-specific shape.
    def __post_init__(self) -> None:
        """Validate scope, immutable interval, Decimal policy, and mode-specific shape."""
        # 规则身份字段必须是正整数，随后把外部字符串转成枚举以固定快照类型。
        for name in ("id", "enterprise_id", "provider_id", "version_no"):
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(getattr(self, name), name)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "scope_type", PricingRuleScope(self.scope_type))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "pricing_mode", GovernancePricingMode(self.pricing_mode))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "native_unit_kind", NativeUnitKind(self.native_unit_kind))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "rounding_scope", RoundingScope(self.rounding_scope))
        # native_unit_code/formula_version 是发布规则的稳定标识，限制长度防止脏配置。
        if not self.native_unit_code or len(self.native_unit_code) > 64:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("native_unit_code is invalid")
        # 根据 not self.formula_version or len(self.formula_version) > 32 选择对应业务分支。
        if not self.formula_version or len(self.formula_version) > 32:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("formula_version is invalid")
        # 调用 sha256_hex 完成当前阶段的外部交互或状态处理。
        sha256_hex(self.checksum, "pricing_rule.checksum")
        # 调用 utc_datetime 获取 effective_from，供后续业务分支继续处理。
        effective_from = utc_datetime(self.effective_from, "effective_from")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "effective_from", effective_from)
        # 有结束时间时必须严格晚于生效时间，形成非空有效区间。
        if self.effective_to is not None:
            # 调用 utc_datetime 获取 effective_to，供后续业务分支继续处理。
            effective_to = utc_datetime(self.effective_to, "effective_to")
            # 根据 effective_to <= effective_from 选择对应业务分支。
            if effective_to <= effective_from:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("pricing rule effective interval is invalid")
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "effective_to", effective_to)
        # 调用 _quantum 完成当前阶段的外部交互或状态处理。
        _quantum(self.native_scale)
        # 调用 _quantum 完成当前阶段的外部交互或状态处理。
        _quantum(self.quota_eq_scale)
        # 舍入模式必须来自白名单，且 scale/tolerance 由同一快照冻结。
        if self.rounding_mode not in SUPPORTED_ROUNDING:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("rounding_mode is unsupported")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "native_to_quota_eq_rate",
            decimal_value(
                self.native_to_quota_eq_rate,
                "native_to_quota_eq_rate",
                positive=self.pricing_mode is not GovernancePricingMode.EXEMPT,
                nonnegative=self.pricing_mode is GovernancePricingMode.EXEMPT,
            ),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "minimum_native_charge",
            decimal_value(self.minimum_native_charge, "minimum_native_charge", nonnegative=True),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "absolute_tolerance",
            decimal_value(self.absolute_tolerance, "absolute_tolerance", nonnegative=True),
        )
        # 调用 _validate_scope 完成当前阶段的外部交互或状态处理。
        self._validate_scope()
        # 调用 _validate_mode_shape 完成当前阶段的外部交互或状态处理。
        self._validate_mode_shape()

    # 业务意图：Enforce whole-rule scope identity without nullable ambiguity.
    def _validate_scope(self) -> None:
        """Enforce whole-rule scope identity without nullable ambiguity."""
        # 三类 scope 对 provider account/product version 的 nullable 组合互斥。
        # Supplier defaults and account overrides are the only pricing scopes.
        valid = (self.scope_type is PricingRuleScope.PROVIDER_DEFAULT and self.provider_account_id is None) or (
            self.scope_type is PricingRuleScope.ACCOUNT_CONTRACT and self.provider_account_id is not None
        )
        # 用 valid 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not valid:
            # 终止 _validate_scope 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("pricing rule scope shape is invalid")
        # Account identity must remain positive in persisted admission snapshots.
        if self.provider_account_id is not None:
            # 调用 positive_int 完成 _validate_scope 此阶段的边界操作
            positive_int(self.provider_account_id, "provider_account_id")

    # Each supported mode has one unambiguous monetary shape.
    def _validate_mode_shape(self) -> None:
        """Validate original-price inputs and explicit exemptions."""
        # 调用 tuple 获取 lines，供后续业务分支继续处理。
        lines = tuple(self.rate_lines)
        # 外部输入只在边界校验；已校验不可变日历可随当前请求内的规则替换共享。
        schedule = (
            self.payg_schedule
            if isinstance(self.payg_schedule, ValidatedCalendar)
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else ValidatedCalendar(self.payg_schedule)
        )
        # 经 bool 取得 modifiers，供 _validate_mode_shape 后续步骤使用
        modifiers = bool(schedule["models"])
        # 调用 object.__setattr__ 完成 _validate_mode_shape 此阶段的边界操作
        object.__setattr__(self, "payg_schedule", schedule)
        # 调用 object.__setattr__ 完成 _validate_mode_shape 此阶段的边界操作
        object.__setattr__(self, "_validated_schedule", schedule)

        # 复用共享边界 app.domains.accounting.tier_pricing，避免在本模块复制其规则
        from app.domains.accounting.tier_pricing import TierPricing

        # 调用 object.__setattr__ 完成 _validate_mode_shape 此阶段的边界操作
        object.__setattr__(
            self,
            "tier_pricing",
            safe_snapshot(
                TierPricing.model_validate(dict(self.tier_pricing)).model_dump(
                    mode="json", exclude_none=True, exclude_defaults=True
                ),
                field_name="tier_pricing",
            ),
        )
        # 调用 object.__setattr__ 完成 _validate_mode_shape 此阶段的边界操作
        object.__setattr__(
            self, "catalog_snapshot", safe_snapshot(self.catalog_snapshot, field_name="catalog_snapshot")
        )
        # 调用 object.__setattr__ 完成 _validate_mode_shape 此阶段的边界操作
        object.__setattr__(
            self,
            "supplier_rule_snapshot",
            safe_snapshot(self.supplier_rule_snapshot, field_name="supplier_rule_snapshot"),
        )
        # 准备 rate_keys，作为当前流程的中间状态或输出数据。
        rate_keys = [(line.collection_id, line.service_tier, line.usage_dimension) for line in lines]
        # 同一模型+tier+dimension 只能有一条发布输入。
        if len(rate_keys) != len(set(rate_keys)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("pricing rule model, tier, and dimension keys must be unique")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "rate_lines", lines)
        # 按量契约必须具有币种单位及正供应商倍率，模型原价由准入阶段绑定。
        if self.pricing_mode is GovernancePricingMode.PAYG:
            # 根据 self.native_unit_kind is not NativeUnitKind.CURRENCY 选择对应业务分支。
            if self.native_unit_kind is not NativeUnitKind.CURRENCY:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("PAYG native unit must be currency")
            # 根据 self.upstream_billing_multiplier is None 选择对应业务分支。
            if self.upstream_billing_multiplier is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("PAYG rule requires upstream_billing_multiplier")
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "upstream_billing_multiplier",
                decimal_value(
                    self.upstream_billing_multiplier,
                    "upstream_billing_multiplier",
                    positive=True,
                ),
            )
            # PAYG headers contain multipliers only; the catalog is bound during admission.
            if self.minimum_native_charge != ZERO:
                # 终止 _validate_mode_shape 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("PAYG minimum charges are not supported")
            # 按量快照不能混入订阅金额或容量，否则相同模式会出现两套换算来源。
            # Subscription procurement terms never enter the request charge formula.
            return

        # A deliberate exemption still requires a zero-valued rule without price inputs.
        if self.pricing_mode is GovernancePricingMode.EXEMPT:
            # 根据 self.native_unit_kind is not NativeUnitKind.NONE 选择对应业务分支。
            if self.native_unit_kind is not NativeUnitKind.NONE:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("EXEMPT native unit must be none")
            # 根据 self.native_to_quota_eq_rate != ZERO 选择对应业务分支。
            if self.native_to_quota_eq_rate != ZERO:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("EXEMPT native rate must be zero")
            # 根据 self.upstream_billing_multiplier is not None or self.minimum_native_charge != ZER… 选择对应业务分支。
            if self.upstream_billing_multiplier is not None or self.minimum_native_charge != ZERO or lines or modifiers:
                # 终止 _validate_mode_shape 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("EXEMPT rule cannot contain pricing inputs")

    # Model quantities are valued against the immutable admission catalog and calendar.
    def _schedule_for_calculation(self) -> ValidatedCalendar:
        """Reuse the deeply immutable calendar validated at the external boundary."""
        # 不再通过序列化比较猜测是否被修改；所有嵌套容器均禁止修改。
        return self._validated_schedule

    def calculate_payg(
        self,
        usage: BillableUsageSnapshot,
        *,
        collection_id: int,
        service_tier: str = "default",
        occurred_at: datetime | None = None,
    ) -> GovernanceValuationSnapshot:
        """Calculate B, N, and Q from provider-billable PAYG quantities."""
        # 只有 PAYG 规则能够解释 billable usage 的模型费率。
        if self.pricing_mode is not GovernancePricingMode.PAYG:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("payg_rule_required")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(collection_id, "collection_id")
        # service tier 是费率行匹配键，不能为空。
        if not service_tier:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("service_tier is required")
        # 准备 lines，作为当前流程的中间状态或输出数据。
        lines = {
            line.usage_dimension: line
            for line in self.rate_lines
            if line.collection_id == collection_id and line.service_tier == service_tier
        }
        # 当前模型/tier 没有任何费率行时不能按默认零价结算。
        if not lines:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError(
                "pricing_rule_model_rates_missing",
                details={
                    "collection_id": collection_id,
                    "service_tier": service_tier,
                },
            )
        # 调用 sorted 获取 missing，供后续业务分支继续处理。
        missing = sorted(name for name, quantity in usage.quantities.items() if quantity != ZERO and name not in lines)
        # 非零 usage 维度必须有对应费率，零值维度可安全忽略。
        if missing:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("pricing_rule_dimensions_missing", details={"dimensions": missing})
        # A reservation or settlement must use an original-price catalog bound at admission.
        if not self.catalog_snapshot or occurred_at is None:
            # 终止 calculate_payg 此条失败路径，将异常交给调用方决定后续处理
            raise GovernancePricingError("payg_admission_catalog_required")
        # 以冻结的准入时点解析各维度峰谷，完成时间和后来发布的日历不参与计算。
        valuation_occurred_at = utc_datetime(occurred_at, "occurred_at")
        # 经 self._schedule_for_calculation(…).resolve 取得 factors，供 calculate_payg 后续步骤使用
        factors = self._schedule_for_calculation().resolve(
            collection_id,
            service_tier,
            valuation_occurred_at,
        )
        # 保存 factor_values 的阶段状态，供 calculate_payg 后续判断与输出复用
        factor_values = factors["multipliers"]
        # Optional per-dimension factors are neutral when absent, including zero-priced cache usage.
        # 准备 raw_components，作为当前流程的中间状态或输出数据。
        raw_components: dict[str, Decimal] = {}
        # 准备 components，作为当前流程的中间状态或输出数据。
        components: dict[str, Decimal] = {}
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with localcontext() as context:
            # 准备 context.prec，作为当前流程的中间状态或输出数据。
            context.prec = 64
            # 每个维度先算 raw native，再按 rounding_scope 决定是否组件级舍入。
            for dimension, line in lines.items():
                # 调用 get 获取 quantity，供后续业务分支继续处理。
                quantity = usage.quantities.get(dimension, ZERO)
                # 用量先除以该维度计价分母，得到保持原币种的未调节费用。
                raw_amount = quantity / line.unit_size * line.native_unit_rate
                # 每个维度独立乘时段倍率；未启用日历时中性倍率为 1。
                amount = raw_amount * Decimal(factor_values.get(dimension, "1"))
                # 根据 self.rounding_scope is RoundingScope.COMPONENT 选择对应业务分支。
                if self.rounding_scope is RoundingScope.COMPONENT:
                    # 调用 _quantize 获取 amount，供后续业务分支继续处理。
                    amount = _quantize(amount, self.native_scale, self.rounding_mode)
                # 准备 raw_components[dimension]，作为当前流程的中间状态或输出数据。
                raw_components[dimension] = raw_amount
                # 准备 components[dimension]，作为当前流程的中间状态或输出数据。
                components[dimension] = amount
            # 调用 sum 获取 raw_baseline，供后续业务分支继续处理。
            raw_baseline = sum(raw_components.values(), ZERO)
            # 调用 sum 获取 baseline，供后续业务分支继续处理。
            baseline = sum(components.values(), ZERO)
            # 分维度调节后汇总，再乘供应商或账号倍率；普通按量没有最低收费兜底。
            unrounded_native = baseline * (self.upstream_billing_multiplier or ZERO)
            # QUOTA_EQ_TOTAL 模式延迟 native 舍入，避免中间舍入改变最终金额。
            native_amount = (
                _quantize(unrounded_native, self.native_scale, self.rounding_mode)
                if self.rounding_scope is not RoundingScope.QUOTA_EQ_TOTAL
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else unrounded_native
            )
            # 准备 unrounded_quota_eq，作为当前流程的中间状态或输出数据。
            unrounded_quota_eq = native_amount * self.native_to_quota_eq_rate
            # 调用 _quantize 获取 quota_eq_amount，供后续业务分支继续处理。
            quota_eq_amount = _quantize(unrounded_quota_eq, self.quota_eq_scale, self.rounding_mode)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return GovernanceValuationSnapshot(
            rule=self,
            native_quantity=sum(usage.quantities.values(), ZERO),
            raw_baseline_native_amount=raw_baseline,
            baseline_native_amount=baseline,
            unrounded_native_amount=unrounded_native,
            native_amount=native_amount,
            unrounded_quota_eq_amount=unrounded_quota_eq,
            quota_eq_amount=quota_eq_amount,
            components=components,
            billable_usage=usage,
            collection_id=collection_id,
            service_tier=service_tier,
            raw_components=raw_components,
            # 返回命中的时段与完整倍率向量，账单可解释每个维度的调整来源。
            time_factors=factors,
            occurred_at=valuation_occurred_at,
        )

    # 业务意图：Return an auditable zero-Q valuation for an explicitly exempt route.
    def calculate_exempt(self) -> GovernanceValuationSnapshot:
        """Return an auditable zero-Q valuation for an explicitly exempt route."""
        # EXEMPT 仍返回完整 valuation 快照，但所有 native/Q 数量固定为零。
        if self.pricing_mode is not GovernancePricingMode.EXEMPT:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GovernancePricingError("exempt_rule_required")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return GovernanceValuationSnapshot(
            rule=self,
            native_quantity=ZERO,
            raw_baseline_native_amount=ZERO,
            baseline_native_amount=ZERO,
            unrounded_native_amount=ZERO,
            native_amount=ZERO,
            unrounded_quota_eq_amount=ZERO,
            quota_eq_amount=_quantize(ZERO, self.quota_eq_scale, self.rounding_mode),
            components={"governance_exempt": ZERO},
            raw_components={"governance_exempt": ZERO},
        )

    # 业务意图：Serialize the immutable rule for request snapshots and audit replay.
    def to_json(self) -> dict[str, Any]:
        """Serialize the immutable rule for request snapshots and audit replay."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "enterprise_id": self.enterprise_id,
            "provider_id": self.provider_id,
            "provider_account_id": self.provider_account_id,
            "scope_type": self.scope_type.value,
            "version_no": self.version_no,
            "pricing_mode": self.pricing_mode.value,
            "native_unit_kind": self.native_unit_kind.value,
            "native_unit_code": self.native_unit_code,
            "native_to_quota_eq_rate": format(self.native_to_quota_eq_rate, "f"),
            "upstream_billing_multiplier": (
                format(self.upstream_billing_multiplier, "f") if self.upstream_billing_multiplier is not None else None
            ),
            "minimum_native_charge": format(self.minimum_native_charge, "f"),
            "native_scale": self.native_scale,
            "quota_eq_scale": self.quota_eq_scale,
            "rounding_mode": self.rounding_mode,
            "rounding_scope": self.rounding_scope.value,
            "absolute_tolerance": format(self.absolute_tolerance, "f"),
            "formula_version": self.formula_version,
            "effective_from": self.effective_from.isoformat(),
            "effective_to": self.effective_to.isoformat() if self.effective_to is not None else None,
            "checksum": self.checksum,
            "rate_lines": [line.to_json() for line in self.rate_lines],
            # 连同目录和继承的供应商规则身份一起序列化，恢复过程不依赖在线配置。
            "payg_schedule": calendar_json(self.payg_schedule),
            "catalog_snapshot": dict(self.catalog_snapshot),
            "supplier_rule_snapshot": dict(self.supplier_rule_snapshot),
            **({"tier_pricing": dict(self.tier_pricing)} if self.tier_pricing else {}),
        }

    # 业务意图：Restore the exact published rule frozen before an upstream dispatch.
    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> GovernancePricingRuleSnapshot:
        """Restore the exact published rule frozen before an upstream dispatch."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            id=int(value["id"]),
            enterprise_id=int(value["enterprise_id"]),
            provider_id=int(value["provider_id"]),
            provider_account_id=(
                int(value["provider_account_id"]) if value.get("provider_account_id") is not None else None
            ),
            scope_type=PricingRuleScope(str(value["scope_type"])),
            version_no=int(value["version_no"]),
            pricing_mode=GovernancePricingMode(str(value["pricing_mode"])),
            native_unit_kind=NativeUnitKind(str(value["native_unit_kind"])),
            native_unit_code=str(value["native_unit_code"]),
            native_to_quota_eq_rate=Decimal(str(value["native_to_quota_eq_rate"])),
            upstream_billing_multiplier=(
                Decimal(str(value["upstream_billing_multiplier"]))
                if value.get("upstream_billing_multiplier") is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            ),
            minimum_native_charge=Decimal(str(value.get("minimum_native_charge") or "0")),
            native_scale=int(value.get("native_scale", 12)),
            quota_eq_scale=int(value.get("quota_eq_scale", 12)),
            rounding_mode=str(value.get("rounding_mode") or "ROUND_HALF_UP"),
            rounding_scope=RoundingScope(str(value.get("rounding_scope") or "quota_eq_total")),
            absolute_tolerance=Decimal(str(value.get("absolute_tolerance") or "0.000000000001")),
            formula_version=str(value.get("formula_version") or "quota-eq-native-v1"),
            effective_from=datetime.fromisoformat(str(value["effective_from"])),
            effective_to=(
                datetime.fromisoformat(str(value["effective_to"])) if value.get("effective_to") is not None else None
            ),
            checksum=str(value["checksum"]),
            rate_lines=tuple(
                NativeDimensionRateSnapshot.from_json(dict(item)) for item in value.get("rate_lines") or ()
            ),
            # 持久化契约必须包含三类计价证据，缺失时直接拒绝恢复，不做旧格式回退。
            payg_schedule=dict(value["payg_schedule"]),
            catalog_snapshot=dict(value["catalog_snapshot"]),
            supplier_rule_snapshot=dict(value["supplier_rule_snapshot"]),
            tier_pricing=dict(value.get("tier_pricing") or {}),
        )

    # 业务意图：Calculate the canonical checksum payload used at publication.
    def calculated_checksum(self) -> str:
        """Calculate the canonical checksum payload used at publication."""
        # 调用 to_json 获取 payload，供后续业务分支继续处理。
        payload = self.to_json()
        # 调用 pop 完成当前阶段的外部交互或状态处理。
        payload.pop("checksum")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return canonical_digest(payload)


# 业务意图：Frozen governance result; actual provider billing evidence is not embedded.
@dataclass(frozen=True)
class GovernanceValuationSnapshot:
    """Frozen governance result; actual provider billing evidence is not embedded."""

    # 准备 rule，作为当前流程的中间状态或输出数据。
    rule: GovernancePricingRuleSnapshot
    # 准备 native_quantity，作为当前流程的中间状态或输出数据。
    native_quantity: Decimal
    # 准备 raw_baseline_native_amount，作为当前流程的中间状态或输出数据。
    raw_baseline_native_amount: Decimal
    # 准备 baseline_native_amount，作为当前流程的中间状态或输出数据。
    baseline_native_amount: Decimal
    # 准备 unrounded_native_amount，作为当前流程的中间状态或输出数据。
    unrounded_native_amount: Decimal
    # 准备 native_amount，作为当前流程的中间状态或输出数据。
    native_amount: Decimal
    # 准备 unrounded_quota_eq_amount，作为当前流程的中间状态或输出数据。
    unrounded_quota_eq_amount: Decimal
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: Decimal
    # 准备 raw_components，作为当前流程的中间状态或输出数据。
    raw_components: Mapping[str, Decimal]
    # 准备 components，作为当前流程的中间状态或输出数据。
    components: Mapping[str, Decimal]
    # 准备 billable_usage，作为当前流程的中间状态或输出数据。
    billable_usage: BillableUsageSnapshot | None = None
    # 准备 collection_id，作为当前流程的中间状态或输出数据。
    collection_id: int | None = None
    # 准备 service_tier，作为当前流程的中间状态或输出数据。
    service_tier: str | None = None
    # Record the winning dimension factors rather than a scalar daily modifier.
    time_factors: Mapping[str, Any] = field(default_factory=dict)
    # 准备 occurred_at，作为当前流程的中间状态或输出数据。
    occurred_at: datetime | None = None

    # 业务意图：Normalize result amounts and freeze the component mapping.
    def __post_init__(self) -> None:
        """Normalize result amounts and freeze the component mapping."""
        # valuation 的每个金额都保存为有限非负 Decimal，确保重算可比较。
        for name in (
            "native_quantity",
            "raw_baseline_native_amount",
            "baseline_native_amount",
            "unrounded_native_amount",
            "native_amount",
            "unrounded_quota_eq_amount",
            "quota_eq_amount",
        ):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, name, decimal_value(getattr(self, name), name, nonnegative=True))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "raw_components",
            MappingProxyType(
                {
                    # raw_components 保留未舍入分项，仅允许非负金额。
                    name: decimal_value(value, f"raw_components.{name}", nonnegative=True)
                    for name, value in self.raw_components.items()
                }
            ),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "components",
            MappingProxyType(
                {
                    # components 是按 rounding_scope 处理后的可审计分项。
                    name: decimal_value(value, f"components.{name}", nonnegative=True)
                    for name, value in self.components.items()
                }
            ),
        )
        # 原价估值必须携带模型与档位；豁免估值不选择价格维度。
        if self.collection_id is not None:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.collection_id, "collection_id")
        # 根据 (self.collection_id is None) != (self.service_tier is None) 选择对应业务分支。
        if (self.collection_id is None) != (self.service_tier is None):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("collection_id and service_tier must be set together")
        # 根据 self.occurred_at is not None 选择对应业务分支。
        if self.occurred_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "occurred_at", utc_datetime(self.occurred_at, "occurred_at"))

    # 业务意图：Serialize every frozen input and pre-round result needed for audit replay.
    def to_json(self) -> dict[str, Any]:
        """Serialize every frozen input and pre-round result needed for audit replay."""
        # 仅序列化本次模型/tier 命中的 rate lines，保留足够输入复核估值。
        selected_rates = [
            line.to_json()
            for line in self.rule.rate_lines
            if self.collection_id is not None
            and line.collection_id == self.collection_id
            and line.service_tier == self.service_tier
        ]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "pricing_rule": {
                "id": self.rule.id,
                "version_no": self.rule.version_no,
                "checksum": self.rule.checksum,
                "formula_version": self.rule.formula_version,
            },
            "collection_id": self.collection_id,
            "service_tier": self.service_tier,
            "occurred_at": self.occurred_at.isoformat() if self.occurred_at else None,
            "billable_usage": self.billable_usage.to_json() if self.billable_usage else None,
            "selected_rate_lines": selected_rates,
            # 审计输出同时保留实际命中倍率和原始版本身份，避免只看到最终金额。
            "time_factors": dict(self.time_factors),
            "catalog_snapshot": dict(self.rule.catalog_snapshot),
            "supplier_rule_snapshot": dict(self.rule.supplier_rule_snapshot),
            "raw_components": {name: format(value, "f") for name, value in self.raw_components.items()},
            "components": {name: format(value, "f") for name, value in self.components.items()},
            "native_quantity": format(self.native_quantity, "f"),
            "raw_baseline_native_amount": format(self.raw_baseline_native_amount, "f"),
            "baseline_native_amount": format(self.baseline_native_amount, "f"),
            "upstream_billing_multiplier": (
                format(self.rule.upstream_billing_multiplier, "f")
                if self.rule.upstream_billing_multiplier is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            ),
            "minimum_native_charge": format(self.rule.minimum_native_charge, "f"),
            "unrounded_native_amount": format(self.unrounded_native_amount, "f"),
            "native_amount": format(self.native_amount, "f"),
            "native_to_quota_eq_rate": format(self.rule.native_to_quota_eq_rate, "f"),
            "unrounded_quota_eq_amount": format(self.unrounded_quota_eq_amount, "f"),
            "quota_eq_amount": format(self.quota_eq_amount, "f"),
            "rounding": {
                "native_scale": self.rule.native_scale,
                "quota_eq_scale": self.rule.quota_eq_scale,
                "rounding_mode": self.rule.rounding_mode,
                "rounding_scope": self.rule.rounding_scope.value,
            },
        }


# 业务意图：Reversal and replacement calculated with the original frozen rule version.
@dataclass(frozen=True)
class GovernanceCorrectionSnapshot:
    """Reversal and replacement calculated with the original frozen rule version."""

    # 准备 original，作为当前流程的中间状态或输出数据。
    original: GovernanceValuationSnapshot
    # 准备 replacement，作为当前流程的中间状态或输出数据。
    replacement: GovernanceValuationSnapshot
    # 准备 reason，作为当前流程的中间状态或输出数据。
    reason: str

    # 业务意图：Prevent a correction from silently switching pricing versions or formulas.
    def __post_init__(self) -> None:
        """Prevent a correction from silently switching pricing versions or formulas."""
        # 准备 original_rule，作为当前流程的中间状态或输出数据。
        original_rule = self.original.rule
        # 准备 replacement_rule，作为当前流程的中间状态或输出数据。
        replacement_rule = self.replacement.rule
        # 冲正与替换必须继续使用同一 rule/version/checksum/formula。
        if (
            original_rule.id,
            original_rule.version_no,
            original_rule.checksum,
            original_rule.formula_version,
        ) != (
            replacement_rule.id,
            replacement_rule.version_no,
            replacement_rule.checksum,
            replacement_rule.formula_version,
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("governance correction must use the original frozen pricing rule")
        # reason 是审计必填项，并受持久化长度约束。
        if not self.reason or len(self.reason) > 512:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("governance correction reason is invalid")

    # 业务意图：Return the exact negative reversal of the original governance Q.
    @property
    def reversal_quota_eq_amount(self) -> Decimal:
        """Return the exact negative reversal of the original governance Q."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return -self.original.quota_eq_amount

    # 业务意图：Return replacement Q minus original Q.
    @property
    def net_quota_eq_amount(self) -> Decimal:
        """Return replacement Q minus original Q."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.replacement.quota_eq_amount - self.original.quota_eq_amount

    # 业务意图：Serialize audit entries without any provider-bill-derived correction.
    def to_json(self) -> dict[str, Any]:
        """Serialize audit entries without any provider-bill-derived correction."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "reason": self.reason,
            "pricing_rule": {
                "id": self.original.rule.id,
                "version_no": self.original.rule.version_no,
                "checksum": self.original.rule.checksum,
                "formula_version": self.original.rule.formula_version,
            },
            "reversal_quota_eq_amount": format(self.reversal_quota_eq_amount, "f"),
            "replacement_quota_eq_amount": format(
                self.replacement.quota_eq_amount,
                "f",
            ),
            "net_quota_eq_amount": format(self.net_quota_eq_amount, "f"),
            "original": self.original.to_json(),
            "replacement": self.replacement.to_json(),
        }


# 业务意图：Recalculate corrected usage with the exact pricing version frozen originally.
def revalue_payg_correction(
    original: GovernanceValuationSnapshot,
    corrected_usage: BillableUsageSnapshot,
    *,
    reason: str,
    occurred_at: datetime | None = None,
) -> GovernanceCorrectionSnapshot:
    """Recalculate corrected usage with the exact pricing version frozen originally."""
    # 只有原估值包含模型+tier 时才能按同一 PAYG rate lines 重算 replacement。
    if original.collection_id is None or original.service_tier is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("PAYG correction requires original model and service tier evidence")
    # 调用 calculate_payg 获取 replacement，供后续业务分支继续处理。
    replacement = original.rule.calculate_payg(
        corrected_usage,
        collection_id=original.collection_id,
        service_tier=original.service_tier,
        occurred_at=occurred_at or original.occurred_at,
    )
    # correction snapshot 保留原始和替换 valuation，供 reversal/replacement 账务落库。
    return GovernanceCorrectionSnapshot(
        original=original,
        replacement=replacement,
        reason=reason,
    )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ActualBillingEvidence",
    "BillableUsageSnapshot",
    "GovernanceCorrectionSnapshot",
    "GovernancePricingError",
    "GovernancePricingMode",
    "GovernancePricingRuleSnapshot",
    "GovernanceValuationSnapshot",
    "NativeDimensionRateSnapshot",
    "NativeUnitKind",
    "PricingRuleScope",
    "RoundingScope",
    "revalue_payg_correction",
]
