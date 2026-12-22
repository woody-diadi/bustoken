"""Secret-safe contracts for the Accounting supply scheduler.

The scheduler consumes terminal-schema projections and lifecycle metadata.  It
never receives plaintext credentials and it never owns a database transaction.
Window reservation versions are persistent fencing tokens: a caller must echo
the version observed at reserve time when it confirms or releases a bundle.

Every status transition in this module is version-fenced (CAS): a caller must
echo the version read earlier, and if any competing writer bumped the version
first the stale caller fails with a fence error instead of clobbering newer
state.  The lifecycle enumerations and score weights declared here are the
single source of truth consumed by the runtime implementation modules.

（补充说明：本模块内所有状态跳转均为“版本围栏/CAS 式”：调用方必须回传读取时
看到的 version；若并发写入方先一步递增了 version，落后的调用方将收到围栏冲突
错误，而不会覆盖更新的状态。本模块声明的生命周期枚举与评分权重是运行时实现
模块共同依赖的唯一事实来源。）
"""

# 模块说明：实现 contracts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping, Sequence 依赖，使 contracts 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 AbstractAsyncContextManager 依赖，使 contracts 使用标准接口完成其职责
from contextlib import AbstractAsyncContextManager

# 装配 dataclass, field 依赖，使 contracts 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 datetime 依赖，使 contracts 使用标准接口完成其职责
from datetime import datetime

# 装配 Decimal 依赖，使 contracts 使用标准接口完成其职责
from decimal import Decimal

# 装配 Enum, StrEnum 依赖，使 contracts 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 re 依赖，使 contracts 使用标准接口完成其职责
import re

# 装配 MappingProxyType 依赖，使 contracts 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Protocol 依赖，使 contracts 使用标准接口完成其职责
from typing import Protocol

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_datetime as utc_datetime

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import nonnegative_int as nonnegative_int

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import positive_int as positive_id


# 调用 compile 获取 _SCOPE_KEY_RE，供后续业务分支继续处理。
_SCOPE_KEY_RE = re.compile(r"(?:system|enterprise:[1-9][0-9]*)")
# 调用 compile 获取 _SAFE_CODE_RE，供后续业务分支继续处理。
_SAFE_CODE_RE = re.compile(r"[a-z][a-z0-9_.:-]{0,127}")
# 调用 compile 获取 _REQUEST_ID_RE，供后续业务分支继续处理。
_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
# 调用 compile 获取 _MODEL_NAME_RE，供后续业务分支继续处理。
_MODEL_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/+@-]{0,254}")
# 调用 Decimal 获取 ZERO，供后续业务分支继续处理。
ZERO = Decimal("0")
# 调用 Decimal 获取 ONE，供后续业务分支继续处理。
ONE = Decimal("1")


# 业务意图：校验并返回系统或企业作用域键。
def scope_key(value: str) -> str:
    """校验并返回系统或企业作用域键。"""

    # 作用域键是租户隔离的基础；格式不匹配时不让调用方继续构造调度数据。
    if not isinstance(value, str) or _SCOPE_KEY_RE.fullmatch(value) is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("scope_key is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验作用域键与企业 ID 的归属关系。
def validate_scope_owner(value: str, enterprise_id: int | None) -> None:
    """校验作用域键与企业 ID 的归属关系。"""

    # 调用 scope_key 完成当前阶段的外部交互或状态处理。
    scope_key(value)
    # system 作用域不属于任何企业，因此 enterprise_id 必须为空。
    if value == "system":
        # 非空企业 ID 会把系统范围数据错误地标记为企业范围，直接拒绝。
        if enterprise_id is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("system scope must not have enterprise_id")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return
    # 调用 int 获取 expected_enterprise_id，供后续业务分支继续处理。
    expected_enterprise_id = int(value.split(":", 1)[1])
    # enterprise:<id> 中的 ID 必须与独立字段一致，防止跨企业读写。
    if enterprise_id != expected_enterprise_id:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("enterprise scope does not match enterprise_id")


# 业务意图：校验有限 Decimal，并按参数决定是否必须严格为正。
def decimal_value(
    value: Decimal,
    field_name: str,
    *,
    positive: bool = False,
) -> Decimal:
    """校验有限 Decimal，并按参数决定是否必须严格为正。"""

    # 非 Decimal 或非有限值不能参与额度/权重计算，避免比较结果不可预测。
    if not isinstance(value, Decimal) or not value.is_finite():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a finite Decimal")
    # positive=True 用于 TTL 比率等必须大于零的字段；否则只禁止负数。
    if positive and value <= ZERO:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be positive")
    # 非正数模式允许零，例如没有已确认用量或没有预留用量。
    if not positive and value < ZERO:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be nonnegative")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验可安全放入状态、资源或错误标识的短字符串。
def safe_code(value: str, field_name: str) -> str:
    """校验可安全放入状态、资源或错误标识的短字符串。"""

    # 统一限制字符集和长度，避免未受控文本进入键名或状态字段。
    if not isinstance(value, str) or _SAFE_CODE_RE.fullmatch(value) is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：清理并校验模型名，返回大小写不敏感的规范形式。
def model_name(value: str, field_name: str = "model") -> str:
    """清理并校验模型名，返回大小写不敏感的规范形式。"""

    # 非字符串不能安全地执行 strip/casefold，也不符合请求模型字段契约。
    if not isinstance(value, str):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} is invalid")
    # 去除首尾空白并折叠大小写，使模型匹配不受调用方书写差异影响。
    normalized = value.strip().casefold()
    # 规范化后仍必须符合允许的模型名字符集和长度上限。
    if _MODEL_NAME_RE.fullmatch(normalized) is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return normalized


# 业务意图：规范化池的模型能力；``None`` 表示不限制模型。
def normalize_supported_models(
    value: object | None,
) -> frozenset[str] | None:
    """规范化池的模型能力；``None`` 表示不限制模型。"""

    # 未配置能力集合时沿用“无限制”语义，不把它转换成空集合。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    if not isinstance(value, (list, tuple, set, frozenset)):
        raise ValueError("supported_models must be an array of model names")
    return frozenset(model_name(item, "supported model") for item in value)


# 业务意图：校验可用于幂等关联请求和尝试的短 ID。
def request_id(value: str) -> str:
    """校验可用于幂等关联请求和尝试的短 ID。"""

    # 请求 ID 会参与租约、预留和账务幂等键，格式不合法时应在入口拒绝。
    if not isinstance(value, str) or _REQUEST_ID_RE.fullmatch(value) is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("request_id is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：配额窗口类型：调度尝试会针对的额度窗口桶。
class WindowType(StrEnum):
    """配额窗口类型：调度尝试会针对的额度窗口桶。

    FIVE_HOUR / WEEKLY / MONTHLY 是服务商原生滚动配额窗口（各窗口时长见
    reservations.py 的 ``window_bucket``）；BALANCE 是服务商预付余额，视为单个
    不重置的窗口。窗口类型（而非任何魔法数字）决定责任口径，调用方不得自行
    新增成员而不补齐对应的桶计算逻辑。
    """

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 FIVE_HOUR，作为当前流程的中间状态或输出数据。
    FIVE_HOUR = "five_hour"
    # 准备 WEEKLY，作为当前流程的中间状态或输出数据。
    WEEKLY = "weekly"
    # 准备 MONTHLY，作为当前流程的中间状态或输出数据。
    MONTHLY = "monthly"
    # 准备 BALANCE，作为当前流程的中间状态或输出数据。
    BALANCE = "balance"


# 每次调度请求默认预留的窗口：一个短滚动窗口（5 小时）、一个周、一个月的
# 组合。BALANCE 被刻意排除在外：只有账户以 prepaid_balance 模式运行时才会
# 预留余额窗口。
STANDARD_WINDOWS = (
    WindowType.FIVE_HOUR,
    WindowType.WEEKLY,
    WindowType.MONTHLY,
)


# 业务意图：凭证在调度入口可用性检查中的结果。
class CredentialReadiness(StrEnum):
    """凭证在调度入口可用性检查中的结果。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 READY，作为当前流程的中间状态或输出数据。
    READY = "ready"
    # 准备 MISSING，作为当前流程的中间状态或输出数据。
    MISSING = "missing"
    # 准备 INACTIVE，作为当前流程的中间状态或输出数据。
    INACTIVE = "inactive"
    # 准备 TYPE_MISMATCH，作为当前流程的中间状态或输出数据。
    TYPE_MISMATCH = "type_mismatch"
    # 准备 EXPIRED，作为当前流程的中间状态或输出数据。
    EXPIRED = "expired"
    # 准备 REFRESHING，作为当前流程的中间状态或输出数据。
    REFRESHING = "refreshing"
    # 准备 BACKOFF，作为当前流程的中间状态或输出数据。
    BACKOFF = "backoff"
    # 准备 INVALID，作为当前流程的中间状态或输出数据。
    INVALID = "invalid"


# 业务意图：上游额度窗口或余额投影的当前状态。
class UpstreamWindowStatus(StrEnum):
    """上游额度窗口或余额投影的当前状态。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 AVAILABLE，作为当前流程的中间状态或输出数据。
    AVAILABLE = "available"
    # 准备 WARNING，作为当前流程的中间状态或输出数据。
    WARNING = "warning"
    # 准备 EXHAUSTED，作为当前流程的中间状态或输出数据。
    EXHAUSTED = "exhausted"
    # 准备 UNKNOWN，作为当前流程的中间状态或输出数据。
    UNKNOWN = "unknown"
    # 准备 STALE，作为当前流程的中间状态或输出数据。
    STALE = "stale"
    # 准备 CREDENTIAL_INVALID，作为当前流程的中间状态或输出数据。
    CREDENTIAL_INVALID = "credential_invalid"


# 业务意图：候选账户未满足调度资格时记录的首个阻断原因。
class BlockReason(StrEnum):
    """候选账户未满足调度资格时记录的首个阻断原因。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 PROVIDER_DISABLED，作为当前流程的中间状态或输出数据。
    PROVIDER_DISABLED = "provider_disabled"
    # 准备 POOL_DISABLED，作为当前流程的中间状态或输出数据。
    POOL_DISABLED = "pool_disabled"
    # 准备 MEMBERSHIP_DISABLED，作为当前流程的中间状态或输出数据。
    MEMBERSHIP_DISABLED = "membership_disabled"
    # 准备 MODEL_UNSUPPORTED，作为当前流程的中间状态或输出数据。
    MODEL_UNSUPPORTED = "model_unsupported"
    # 准备 QUOTA_SOURCE_INVALID，作为当前流程的中间状态或输出数据。
    QUOTA_SOURCE_INVALID = "quota_source_invalid"
    # 准备 ACCOUNT_DISABLED，作为当前流程的中间状态或输出数据。
    ACCOUNT_DISABLED = "account_disabled"
    # 准备 ACCOUNT_REAUTH_REQUIRED，作为当前流程的中间状态或输出数据。
    ACCOUNT_REAUTH_REQUIRED = "account_reauth_required"
    # 准备 ACCOUNT_CREDENTIAL_UNREADABLE，作为当前流程的中间状态或输出数据。
    ACCOUNT_CREDENTIAL_UNREADABLE = "account_credential_unreadable"
    # 准备 CREDENTIAL_MISSING，作为当前流程的中间状态或输出数据。
    CREDENTIAL_MISSING = "credential_missing"
    # 准备 CREDENTIAL_INACTIVE，作为当前流程的中间状态或输出数据。
    CREDENTIAL_INACTIVE = "credential_inactive"
    # 准备 CREDENTIAL_TYPE_MISMATCH，作为当前流程的中间状态或输出数据。
    CREDENTIAL_TYPE_MISMATCH = "credential_type_mismatch"
    # 准备 CREDENTIAL_EXPIRED，作为当前流程的中间状态或输出数据。
    CREDENTIAL_EXPIRED = "credential_expired"
    # 准备 CREDENTIAL_REFRESHING，作为当前流程的中间状态或输出数据。
    CREDENTIAL_REFRESHING = "credential_refreshing"
    # 准备 CREDENTIAL_BACKOFF，作为当前流程的中间状态或输出数据。
    CREDENTIAL_BACKOFF = "credential_backoff"
    # 准备 CREDENTIAL_INVALID，作为当前流程的中间状态或输出数据。
    CREDENTIAL_INVALID = "credential_invalid"
    # 准备 CIRCUIT_OPEN，作为当前流程的中间状态或输出数据。
    CIRCUIT_OPEN = "circuit_open"
    # 准备 RATE_LIMITED，作为当前流程的中间状态或输出数据。
    RATE_LIMITED = "rate_limited"
    # 准备 TEMP_UNAVAILABLE，作为当前流程的中间状态或输出数据。
    TEMP_UNAVAILABLE = "temporarily_unavailable"
    # 准备 NATIVE_BALANCE_MISSING，作为当前流程的中间状态或输出数据。
    NATIVE_BALANCE_MISSING = "native_balance_missing"
    # 准备 NATIVE_BALANCE_STALE，作为当前流程的中间状态或输出数据。
    NATIVE_BALANCE_STALE = "native_balance_stale"
    # 准备 NATIVE_BALANCE_FLOOR，作为当前流程的中间状态或输出数据。
    NATIVE_BALANCE_FLOOR = "native_balance_floor"
    # 准备 WINDOW_MISSING，作为当前流程的中间状态或输出数据。
    WINDOW_MISSING = "window_missing"
    # 准备 WINDOW_UNKNOWN，作为当前流程的中间状态或输出数据。
    WINDOW_UNKNOWN = "window_unknown"
    # 准备 WINDOW_STALE，作为当前流程的中间状态或输出数据。
    WINDOW_STALE = "window_stale"
    # 准备 WINDOW_CREDENTIAL_INVALID，作为当前流程的中间状态或输出数据。
    WINDOW_CREDENTIAL_INVALID = "window_credential_invalid"
    # 准备 WINDOW_EXHAUSTED，作为当前流程的中间状态或输出数据。
    WINDOW_EXHAUSTED = "window_exhausted"
    # 准备 WINDOW_INSUFFICIENT，作为当前流程的中间状态或输出数据。
    WINDOW_INSUFFICIENT = "window_insufficient"
    # 准备 LOCAL_POLICY_MISSING，作为当前流程的中间状态或输出数据。
    LOCAL_POLICY_MISSING = "local_policy_missing"
    # 准备 CONCURRENCY_EXHAUSTED，作为当前流程的中间状态或输出数据。
    CONCURRENCY_EXHAUSTED = "concurrency_exhausted"


# 业务意图：One isolated provider-native balance or credit product.
@dataclass(frozen=True)
class NativeBalance:
    """One isolated provider-native balance or credit product."""

    # 准备 native_resource_code，作为当前流程的中间状态或输出数据。
    native_resource_code: str
    # 准备 remaining_value，作为当前流程的中间状态或输出数据。
    remaining_value: Decimal
    # 准备 unit，作为当前流程的中间状态或输出数据。
    unit: str
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 准备 stale_at，作为当前流程的中间状态或输出数据。
    stale_at: datetime
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: UpstreamWindowStatus = UpstreamWindowStatus.AVAILABLE
    # 准备 floor_value，作为当前流程的中间状态或输出数据。
    floor_value: Decimal | None = None

    # 业务意图：校验余额标识、数值和观测时间，并统一时间到 UTC。
    def __post_init__(self) -> None:
        """校验余额标识、数值和观测时间，并统一时间到 UTC。"""

        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.native_resource_code.lower(), "native_resource_code")
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.remaining_value, "remaining_value")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.unit.lower(), "unit")
        # 调用 utc_datetime 获取 observed，供后续业务分支继续处理。
        observed = utc_datetime(self.observed_at, "observed_at")
        # 调用 utc_datetime 获取 stale，供后续业务分支继续处理。
        stale = utc_datetime(self.stale_at, "stale_at")
        # stale_at 是本次观测可继续使用的截止时间，不能早于观测发生时间。
        if stale < observed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("stale_at must not precede observed_at")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "observed_at", observed)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "stale_at", stale)
        # 允许调用方传入字符串枚举值，但内部统一保存为枚举实例。
        if not isinstance(self.status, UpstreamWindowStatus):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "status", UpstreamWindowStatus(self.status))
        # 未提供余额下限时表示该资源没有额外的本地地板值约束。
        if self.floor_value is not None:
            # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
            decimal_value(self.floor_value, "floor_value")


# 业务意图：Current immutable view of one upstream quota-window projection.
@dataclass(frozen=True)
class UpstreamWindow:
    """Current immutable view of one upstream quota-window projection."""

    # 准备 window_type，作为当前流程的中间状态或输出数据。
    window_type: WindowType
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: UpstreamWindowStatus
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 准备 stale_at，作为当前流程的中间状态或输出数据。
    stale_at: datetime
    # 准备 reset_at，作为当前流程的中间状态或输出数据。
    reset_at: datetime | None = None
    # 准备 limit_value，作为当前流程的中间状态或输出数据。
    limit_value: Decimal | None = None
    # 准备 remaining_value，作为当前流程的中间状态或输出数据。
    remaining_value: Decimal | None = None
    # 准备 utilization，作为当前流程的中间状态或输出数据。
    utilization: Decimal | None = None
    # 准备 unit，作为当前流程的中间状态或输出数据。
    unit: str | None = None
    # 准备 quality，作为当前流程的中间状态或输出数据。
    quality: str = "unknown"
    # 准备 native_resource_code，作为当前流程的中间状态或输出数据。
    native_resource_code: str | None = None
    # 准备 safety_ratio，作为当前流程的中间状态或输出数据。
    safety_ratio: Decimal = ONE
    # 准备 relay_observation，作为当前流程的中间状态或输出数据。
    relay_observation: bool = False

    # 业务意图：校验窗口状态、数值范围和观测时间，并规范化可选字段。
    def __post_init__(self) -> None:
        """校验窗口状态、数值范围和观测时间，并规范化可选字段。"""

        # 外部适配器可能传入字符串枚举；后续调度比较统一使用 WindowType。
        if not isinstance(self.window_type, WindowType):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "window_type", WindowType(self.window_type))
        # 根据 not isinstance(self.status, UpstreamWindowStatus) 选择对应业务分支。
        if not isinstance(self.status, UpstreamWindowStatus):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "status", UpstreamWindowStatus(self.status))
        # 准备 resource_code，作为当前流程的中间状态或输出数据。
        resource_code = self.native_resource_code or self.window_type.value
        # 缺省资源码使用窗口类型；空值或超长值会破坏余额隔离，必须拒绝。
        if not isinstance(resource_code, str) or not resource_code or len(resource_code) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("native_resource_code is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "native_resource_code", resource_code)
        # 调用 utc_datetime 获取 observed_at，供后续业务分支继续处理。
        observed_at = utc_datetime(self.observed_at, "observed_at")
        # 调用 utc_datetime 获取 stale_at，供后续业务分支继续处理。
        stale_at = utc_datetime(self.stale_at, "stale_at")
        # 窗口投影的有效期不能在观测前结束，否则调度无法判断新鲜度。
        if stale_at < observed_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("stale_at must not precede observed_at")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "observed_at", observed_at)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "stale_at", stale_at)
        # reset_at 为空表示上游没有提供可用的重置时刻，其余时间仍需统一到 UTC。
        if self.reset_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "reset_at", utc_datetime(self.reset_at, "reset_at"))
        # 根据 self.limit_value is not None 选择对应业务分支。
        if self.limit_value is not None:
            # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
            decimal_value(self.limit_value, "limit_value")
        # 根据 self.remaining_value is not None 选择对应业务分支。
        if self.remaining_value is not None:
            # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
            decimal_value(self.remaining_value, "remaining_value")
        # 根据 self.utilization is not None 选择对应业务分支。
        if self.utilization is not None:
            # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
            decimal_value(self.utilization, "utilization")
            # 利用率是 0..1 的比例，超过 1 不能作为有效窗口评分输入。
            if self.utilization > ONE:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("utilization must not exceed one")
        # 根据 self.unit is not None 选择对应业务分支。
        if self.unit is not None:
            # 调用 safe_code 完成当前阶段的外部交互或状态处理。
            safe_code(self.unit, "window unit")
        # 根据 self.quality not in {'exact', 'partial', 'derived', 'manual', 'unknown'} 选择对应业务分支。
        if self.quality not in {"exact", "partial", "derived", "manual", "unknown"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("window quality is invalid")
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.safety_ratio, "safety_ratio", positive=True)
        # 安全系数只能缩小可用额度，不能放大上游窗口上限。
        if self.safety_ratio > ONE:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("safety_ratio must not exceed one")


# 业务意图：Non-secret routing metadata used to traverse a fallback chain.
@dataclass(frozen=True)
class PoolRoute:
    """Non-secret routing metadata used to traverse a fallback chain."""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 pool_id，作为当前流程的中间状态或输出数据。
    pool_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 fallback_pool_id，作为当前流程的中间状态或输出数据。
    fallback_pool_id: int | None = None

    # 业务意图：校验池及可选回退池的非敏感路由标识。
    def __post_init__(self) -> None:
        """校验池及可选回退池的非敏感路由标识。"""

        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.pool_id, "pool_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.provider_id, "provider_id")
        # None 表示没有回退池；存在时必须是可继续查询的正整数 ID。
        if self.fallback_pool_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.fallback_pool_id, "fallback_pool_id")


# 业务意图：调度评分和资格判断所需的全部非敏感账户事实。
@dataclass(frozen=True)
class CandidateFacts:
    """调度评分和资格判断所需的全部非敏感账户事实。"""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 pool_id，作为当前流程的中间状态或输出数据。
    pool_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 supported_models，作为当前流程的中间状态或输出数据。
    supported_models: frozenset[str] | None = None
    # 准备 provider_active，作为当前流程的中间状态或输出数据。
    provider_active: bool = True
    # 准备 pool_active，作为当前流程的中间状态或输出数据。
    pool_active: bool = True
    # 准备 membership_enabled，作为当前流程的中间状态或输出数据。
    membership_enabled: bool = True
    # 准备 quota_source_ready，作为当前流程的中间状态或输出数据。
    quota_source_ready: bool = True
    # 调用 frozenset 获取 quota_required_windows，供后续业务分支继续处理。
    quota_required_windows: frozenset[WindowType] = frozenset()
    # 准备 manual_only，作为当前流程的中间状态或输出数据。
    manual_only: bool = False
    # 调用 frozenset 获取 local_policy_windows，供后续业务分支继续处理。
    local_policy_windows: frozenset[WindowType] = frozenset()
    # 准备 account_manual_status，作为当前流程的中间状态或输出数据。
    account_manual_status: str = "enabled"
    # 准备 credential_readiness，作为当前流程的中间状态或输出数据。
    credential_readiness: CredentialReadiness = CredentialReadiness.READY
    # 准备 credential_recovery_at，作为当前流程的中间状态或输出数据。
    credential_recovery_at: datetime | None = None
    # 准备 availability_mode，作为当前流程的中间状态或输出数据。
    availability_mode: str = "quota_windows"
    # 准备 native_balances，作为当前流程的中间状态或输出数据。
    native_balances: tuple[NativeBalance, ...] = ()
    # 准备 windows，作为当前流程的中间状态或输出数据。
    windows: tuple[UpstreamWindow, ...] = ()
    # 准备 circuit_state，作为当前流程的中间状态或输出数据。
    circuit_state: str = "closed"
    # 准备 failure_score，作为当前流程的中间状态或输出数据。
    failure_score: int = 0
    # 准备 rate_limited_until，作为当前流程的中间状态或输出数据。
    rate_limited_until: datetime | None = None
    # 准备 temp_unavailable_until，作为当前流程的中间状态或输出数据。
    temp_unavailable_until: datetime | None = None
    # 准备 active_lease_count，作为当前流程的中间状态或输出数据。
    active_lease_count: int = 0
    # 准备 max_concurrency，作为当前流程的中间状态或输出数据。
    max_concurrency: int = 1
    # 准备 next_lease_expiry，作为当前流程的中间状态或输出数据。
    next_lease_expiry: datetime | None = None
    # 调度选择输入：``priority`` 数值越小优先级越高（按 1/(1+priority) 计分）；
    # ``weight`` 乘在核心得分上（成员关系 weight_override 优先于账户权重）；
    # ``sticky`` 标记被 sticky_key_hash 绑定的账户，用于同分时路由保持一致。
    # 各项如何参与计分见 scheduler._score。
    priority: int = 100
    # 调用 Decimal 获取 weight，供后续业务分支继续处理。
    weight: Decimal = Decimal("1")
    # 准备 sticky，作为当前流程的中间状态或输出数据。
    sticky: bool = False

    # 业务意图：校验账户事实的作用域、状态、窗口唯一性和评分输入。
    def __post_init__(self) -> None:
        """校验账户事实的作用域、状态、窗口唯一性和评分输入。"""

        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.pool_id, "pool_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.provider_id, "provider_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "supported_models",
            normalize_supported_models(self.supported_models),
        )
        # 手工状态只允许调度器已知的四种值，未知状态不能被误判为可用。
        if self.account_manual_status not in {
            "enabled",
            "disabled",
            "reauth_required",
            "credential_unreadable",
        }:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("account_manual_status is invalid")
        # 允许序列化边界传入字符串，但在候选对象内统一为枚举值。
        if not isinstance(self.credential_readiness, CredentialReadiness):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "credential_readiness",
                CredentialReadiness(self.credential_readiness),
            )
        # 调用 frozenset 获取 local_policy_windows，供后续业务分支继续处理。
        local_policy_windows = frozenset(
            item if isinstance(item, WindowType) else WindowType(item) for item in self.local_policy_windows
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "local_policy_windows", local_policy_windows)
        # 调用 frozenset 获取 quota_required_windows，供后续业务分支继续处理。
        quota_required_windows = frozenset(
            item if isinstance(item, WindowType) else WindowType(item) for item in self.quota_required_windows
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "quota_required_windows", quota_required_windows)
        # 恢复时间为空表示没有安排凭证恢复；存在时统一为 UTC。
        if self.credential_recovery_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "credential_recovery_at",
                utc_datetime(self.credential_recovery_at, "credential_recovery_at"),
            )
        # 可用性模式决定后续检查窗口还是原生余额；未知模式不能进入调度。
        if self.availability_mode not in {
            "quota_windows",
            "prepaid_balance",
            "unlimited",
        }:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("availability_mode is invalid")
        # 调用 tuple 获取 balances，供后续业务分支继续处理。
        balances = tuple(self.native_balances)
        # 准备 balance_codes，作为当前流程的中间状态或输出数据。
        balance_codes = [item.native_resource_code for item in balances]
        # 同一资源码只能有一条余额投影，否则评分会重复计算同一份余额。
        if len(balance_codes) != len(set(balance_codes)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("native balances must be isolated by resource code")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "native_balances", balances)
        # 调用 tuple 获取 windows，供后续业务分支继续处理。
        windows = tuple(self.windows)
        # 准备 window_keys，作为当前流程的中间状态或输出数据。
        window_keys = [(window.window_type, window.native_resource_code) for window in windows]
        # 窗口类型与资源码组合必须唯一，避免同一上游窗口出现重复投影。
        if len(window_keys) != len(set(window_keys)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("candidate windows must be unique")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "windows", windows)
        # 熔断状态只接受关闭、打开和半开三态，其他值没有对应调度语义。
        if self.circuit_state not in {"closed", "open", "half_open"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("circuit_state is invalid")
        # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
        nonnegative_int(self.failure_score, "failure_score")
        # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
        nonnegative_int(self.active_lease_count, "active_lease_count")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.max_concurrency, "max_concurrency")
        # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
        nonnegative_int(self.priority, "priority")
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.weight, "weight", positive=True)
        # 遍历 ('rate_limited_until', 'temp_unavailable_until', 'next_lease_expiry')，逐项执行当前集合的处理逻辑。
        for field_name in (
            "rate_limited_until",
            "temp_unavailable_until",
            "next_lease_expiry",
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, field_name)
            # 可选截止时间为空时保留“未设置”；有值时转为 UTC 供比较和重试计算。
            if value is not None:
                # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                object.__setattr__(self, field_name, utc_datetime(value, field_name))


# 业务意图：定义类型 SchedulingRequest 相关的领域状态、数据契约或服务边界。
@dataclass(frozen=True)
class SchedulingRequest:
    """定义类型 SchedulingRequest 相关的领域状态、数据契约或服务边界。"""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 pool_id，作为当前流程的中间状态或输出数据。
    pool_id: int
    # 准备 requested_model，作为当前流程的中间状态或输出数据。
    requested_model: str
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: Decimal
    # 准备 now，作为当前流程的中间状态或输出数据。
    now: datetime
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    collection_id: int | None = None
    # 保存 request_id 的阶段状态，供 contracts 后续判断与输出复用
    request_id: str | None = None
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int | None = None
    # 准备 required_windows，作为当前流程的中间状态或输出数据。
    required_windows: tuple[WindowType, ...] = STANDARD_WINDOWS
    # 准备 sticky_key_hash，作为当前流程的中间状态或输出数据。
    sticky_key_hash: bytes | None = None
    # 调用 frozenset 获取 excluded_account_ids，供后续业务分支继续处理。
    excluded_account_ids: frozenset[int] = frozenset()
    # 准备 pointed_provider_id，作为当前流程的中间状态或输出数据。
    pointed_provider_id: int | None = None

    # 业务意图：校验调度请求的租户、模型、额度估算和候选筛选条件。
    def __post_init__(self) -> None:
        """校验调度请求的租户、模型、额度估算和候选筛选条件。"""

        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.enterprise_id, "enterprise_id")
        # 允许 system 或对应 enterprise:<id> 作用域，拒绝跨企业请求。
        if self.scope_key != f"enterprise:{self.enterprise_id}":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("scope_key does not match enterprise_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.pool_id, "pool_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "requested_model",
            model_name(self.requested_model, "requested_model"),
        )
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.estimated_quota_eq, "estimated_quota_eq", positive=True)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "now", utc_datetime(self.now, "now"))
        # request_id 与 attempt_no 要么同时存在（可追踪尝试），要么同时缺失。
        if (self.request_id is None) != (self.attempt_no is None):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("request_id and attempt_no must be present together")
        # 根据 self.request_id is not None 选择对应业务分支。
        if self.request_id is not None:
            # 调用 request_id 完成当前阶段的外部交互或状态处理。
            request_id(self.request_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert self.attempt_no is not None
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.attempt_no, "attempt_no")
        # 调用 tuple 获取 windows，供后续业务分支继续处理。
        windows = tuple(item if isinstance(item, WindowType) else WindowType(item) for item in self.required_windows)
        # 至少需要一个且不能重复声明窗口，避免额度责任重复或遗漏。
        if not windows or len(windows) != len(set(windows)):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("required_windows must be non-empty and unique")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "required_windows", windows)
        # 粘性键为空表示不启用粘性；存在时只接受 16..64 字节哈希值。
        if self.sticky_key_hash is not None and (
            not isinstance(self.sticky_key_hash, bytes) or not 16 <= len(self.sticky_key_hash) <= 64
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("sticky_key_hash must contain 16..64 bytes")
        # 调用 frozenset 获取 excluded，供后续业务分支继续处理。
        excluded = frozenset(self.excluded_account_ids)
        # 排除列表中的每项必须是正整数，集合化后供调度器 O(1) 查询。
        if any(isinstance(item, bool) or not isinstance(item, int) or item <= 0 for item in excluded):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("excluded_account_ids must contain positive integers")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "excluded_account_ids", excluded)
        # pointed_provider_id 为空表示不限定供应商；有值时校验为有效 ID。
        if self.pointed_provider_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.pointed_provider_id, "pointed_provider_id")


# 业务意图：候选账户排序的加权计分系数。
@dataclass(frozen=True)
class ScoreWeights:
    """候选账户排序的加权计分系数。

    五个核心权重来自部署配置，之和为 1.0；它们分别缩放 scheduler._score 中
    归一化后的各维度得分。成员关系 ``weight`` 乘在加权核心得分上，随后
    ``sticky_bonus`` 以固定值加在末尾，作为粘性路由账户的决胜分。
    """

    # 核心分：1/(1+priority)——priority 数值越小排名越高。
    priority: Decimal = Decimal("0.30")
    # 核心分：空闲并发比 (max_concurrency - active) / max_concurrency。
    load: Decimal = Decimal("0.20")
    # 核心分：剩余配额容量比（窗口/原生余额的余量）。
    quota_capacity: Decimal = Decimal("0.25")
    # 核心分：投影新鲜度（窗口剩余生命周期 / 总生命周期）。
    quota_freshness: Decimal = Decimal("0.15")
    # 核心分：1/(1+failure_score)，熔断半开（half_open）时再衰减。
    health: Decimal = Decimal("0.10")
    # 粘性路由账户的固定加分，不参与成员权重乘法。
    sticky_bonus: Decimal = Decimal("0.10")

    # 业务意图：校验各评分权重为有限非负数且至少有一个核心维度生效。
    def __post_init__(self) -> None:
        """校验各评分权重为有限非负数且至少有一个核心维度生效。"""

        # 遍历 ('priority', 'load', 'quota_capacity', 'quota_freshness', 'health', 'st…，逐项执行当前集合的处理逻辑。
        for field_name in (
            "priority",
            "load",
            "quota_capacity",
            "quota_freshness",
            "health",
            "sticky_bonus",
        ):
            # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
            decimal_value(getattr(self, field_name), field_name)
        # 全部核心权重为零时无法区分候选，拒绝构造无意义的评分配置。
        if self.priority + self.load + self.quota_capacity + self.quota_freshness + self.health <= ZERO:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("at least one core score weight must be positive")


# 业务意图：保存候选账户各评分维度、成员权重和最终总分。
@dataclass(frozen=True)
class ScoreBreakdown:
    """保存候选账户各评分维度、成员权重和最终总分。"""

    # 准备 priority，作为当前流程的中间状态或输出数据。
    priority: Decimal
    # 准备 load，作为当前流程的中间状态或输出数据。
    load: Decimal
    # 准备 quota_capacity，作为当前流程的中间状态或输出数据。
    quota_capacity: Decimal
    # 准备 quota_freshness，作为当前流程的中间状态或输出数据。
    quota_freshness: Decimal
    # 准备 health，作为当前流程的中间状态或输出数据。
    health: Decimal
    # 准备 sticky_bonus，作为当前流程的中间状态或输出数据。
    sticky_bonus: Decimal
    # 准备 membership_weight，作为当前流程的中间状态或输出数据。
    membership_weight: Decimal
    # 准备 total，作为当前流程的中间状态或输出数据。
    total: Decimal


# 业务意图：记录一个候选账户的资格结果、阻断原因和可选重试时间。
@dataclass(frozen=True)
class CandidateDecision:
    """记录一个候选账户的资格结果、阻断原因和可选重试时间。"""

    # 准备 pool_id，作为当前流程的中间状态或输出数据。
    pool_id: int
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 availability_mode，作为当前流程的中间状态或输出数据。
    availability_mode: str
    # 准备 eligible，作为当前流程的中间状态或输出数据。
    eligible: bool
    # 准备 first_block_reason，作为当前流程的中间状态或输出数据。
    first_block_reason: BlockReason | None
    # 准备 blocked_window，作为当前流程的中间状态或输出数据。
    blocked_window: WindowType | None
    # 准备 retry_at，作为当前流程的中间状态或输出数据。
    retry_at: datetime | None
    # 准备 score，作为当前流程的中间状态或输出数据。
    score: ScoreBreakdown | None
    # 准备 max_concurrency，作为当前流程的中间状态或输出数据。
    max_concurrency: int

    # 业务意图：校验候选 ID、可用性模式、并发上限及重试时间。
    def __post_init__(self) -> None:
        """校验候选 ID、可用性模式、并发上限及重试时间。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.pool_id, "pool_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.provider_id, "provider_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调度器只理解这三种资源模式，其他模式不能安全选择账户。
        if self.availability_mode not in {
            "quota_windows",
            "prepaid_balance",
            "unlimited",
        }:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("availability_mode is invalid")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.max_concurrency, "max_concurrency")
        # None 表示当前没有可计算的重试时刻；存在时统一为 UTC。
        if self.retry_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "retry_at",
                utc_datetime(self.retry_at, "retry_at"),
            )


# 业务意图：返回已选账户/池、全部候选决策及没有立即成功时的重试时间。
@dataclass(frozen=True)
class SchedulingResult:
    """返回已选账户/池、全部候选决策及没有立即成功时的重试时间。"""

    # 准备 selected_account_id，作为当前流程的中间状态或输出数据。
    selected_account_id: int | None
    # 准备 decisions，作为当前流程的中间状态或输出数据。
    decisions: tuple[CandidateDecision, ...]
    # 准备 retry_at，作为当前流程的中间状态或输出数据。
    retry_at: datetime | None
    # 准备 selected_pool_id，作为当前流程的中间状态或输出数据。
    selected_pool_id: int | None = None
    # 准备 evaluated_pool_ids，作为当前流程的中间状态或输出数据。
    evaluated_pool_ids: tuple[int, ...] = ()

    # 业务意图：校验选中账户与池的成对关系及已评估池 ID。
    def __post_init__(self) -> None:
        """校验选中账户与池的成对关系及已评估池 ID。"""

        # 未选中时两个字段都应为空；选中时必须同时携带，避免丢失路由上下文。
        if self.selected_account_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.selected_account_id, "selected_account_id")
        # 根据 self.selected_pool_id is not None 选择对应业务分支。
        if self.selected_pool_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.selected_pool_id, "selected_pool_id")
        # 根据 (self.selected_account_id is None) != (self.selected_pool_id is None) 选择对应业务分支。
        if (self.selected_account_id is None) != (self.selected_pool_id is None):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("selected account and pool must be present together")
        # 调用 tuple 获取 pool_ids，供后续业务分支继续处理。
        pool_ids = tuple(self.evaluated_pool_ids)
        # 评估路径只记录正整数池 ID，供调用方解释回退链遍历结果。
        if any(isinstance(pool_id, bool) or not isinstance(pool_id, int) or pool_id <= 0 for pool_id in pool_ids):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("evaluated_pool_ids are invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "evaluated_pool_ids", pool_ids)


# 业务意图：Fail-closed invalid fallback graph or repository metadata.
class FallbackPoolConfigurationError(RuntimeError):
    """Fail-closed invalid fallback graph or repository metadata."""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(
        self,
        code: str,
        pool_path: Sequence[int],
    ) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 safe_code 获取 self.code，供后续业务分支继续处理。
        self.code = safe_code(code, "fallback error code")
        # 调用 tuple 获取 self.pool_path，供后续业务分支继续处理。
        self.pool_path = tuple(pool_path)
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(f"{self.code}: {self.pool_path}")


# 业务意图：调度完成但没有任何可供尝试的账户。
class NoSchedulableAccountError(RuntimeError):
    """调度完成但没有任何可供尝试的账户。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, result: SchedulingResult) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__("no schedulable provider account")
        # 准备 self.result，作为当前流程的中间状态或输出数据。
        self.result = result


# 业务意图：从调用方当前事务读取池路由和候选账户事实。
class CandidateRepository(Protocol):
    """从调用方当前事务读取池路由和候选账户事实。"""

    # 业务意图：读取一个池及其回退池的非敏感路由信息。
    async def load_pool_route(
        self,
        pool_id: int,
    ) -> PoolRoute | None:
        """读取一个池及其回退池的非敏感路由信息。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按请求作用域和池范围读取候选账户事实。
    async def load_candidates(
        self,
        request: SchedulingRequest,
    ) -> tuple[CandidateFacts, ...]:
        """按请求作用域和池范围读取候选账户事实。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：一个账户窗口的本地保护策略和版本围栏。
@dataclass(frozen=True)
class WindowPolicy:
    """一个账户窗口的本地保护策略和版本围栏。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 window_type，作为当前流程的中间状态或输出数据。
    window_type: WindowType
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool
    # 准备 reserve_mode，作为当前流程的中间状态或输出数据。
    reserve_mode: str
    # 准备 safety_ratio，作为当前流程的中间状态或输出数据。
    safety_ratio: Decimal
    # 准备 native_balance_floor，作为当前流程的中间状态或输出数据。
    native_balance_floor: Decimal | None
    # 准备 native_balance_unit，作为当前流程的中间状态或输出数据。
    native_balance_unit: str | None
    # 准备 fallback_only，作为当前流程的中间状态或输出数据。
    fallback_only: bool
    # 准备 configured_at，作为当前流程的中间状态或输出数据。
    configured_at: datetime
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验策略作用域、窗口类型、预留模式、比例和版本。
    def __post_init__(self) -> None:
        """校验策略作用域、窗口类型、预留模式、比例和版本。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.id, "policy id")
        # 根据 self.enterprise_id is not None 选择对应业务分支。
        if self.enterprise_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.enterprise_id, "enterprise_id")
        # 调用 validate_scope_owner 完成当前阶段的外部交互或状态处理。
        validate_scope_owner(self.scope_key, self.enterprise_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 根据 not isinstance(self.window_type, WindowType) 选择对应业务分支。
        if not isinstance(self.window_type, WindowType):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "window_type", WindowType(self.window_type))
        # 根据 self.reserve_mode not in {'observed_only', 'native_balance_only'} 选择对应业务分支。
        if self.reserve_mode not in {"observed_only", "native_balance_only"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("reserve_mode is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "configured_at",
            utc_datetime(self.configured_at, "configured_at"),
        )
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.version, "policy version")
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.safety_ratio, "safety_ratio", positive=True)
        # 安全比例只允许缩小额度上限，超过 1 会使保护策略失去约束作用。
        if self.safety_ratio > ONE:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("policy safety ratio cannot exceed one")
        # 根据 self.native_balance_floor is not None 选择对应业务分支。
        if self.native_balance_floor is not None:
            # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
            decimal_value(self.native_balance_floor, "native_balance_floor")
        # 根据 (self.native_balance_floor is None) != (self.native_balance_unit is None) 选择对应业务分支。
        if (self.native_balance_floor is None) != (self.native_balance_unit is None):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("native balance floor and unit must be present together")
        # 根据 self.native_balance_unit is not None 选择对应业务分支。
        if self.native_balance_unit is not None:
            # 调用 safe_code 完成当前阶段的外部交互或状态处理。
            safe_code(self.native_balance_unit.lower(), "native_balance_unit")
        # 根据 self.reserve_mode == 'native_balance_only' and self.window_type is not WindowType… 选择对应业务分支。
        if self.reserve_mode == "native_balance_only" and self.window_type is not WindowType.BALANCE:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("native_balance_only requires a balance window")


# 业务意图：一次窗口预留使用的 UTC 起止时间桶。
@dataclass(frozen=True)
class WindowBucket:
    """一次窗口预留使用的 UTC 起止时间桶。"""

    # 准备 starts_at，作为当前流程的中间状态或输出数据。
    starts_at: datetime
    # 准备 ends_at，作为当前流程的中间状态或输出数据。
    ends_at: datetime

    # 业务意图：在数据类构造后校验并整理 方法 __post_init__ 的派生状态。
    def __post_init__(self) -> None:
        """在数据类构造后校验并整理 方法 __post_init__ 的派生状态。"""
        # 调用 utc_datetime 获取 start，供后续业务分支继续处理。
        start = utc_datetime(self.starts_at, "bucket starts_at")
        # 调用 utc_datetime 获取 end，供后续业务分支继续处理。
        end = utc_datetime(self.ends_at, "bucket ends_at")
        # 结束时间必须晚于开始时间，否则容量统计无法形成有效区间。
        if end <= start:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("window bucket must be positive")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "starts_at", start)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "ends_at", end)


# 业务意图：一个窗口桶中已确认和仍预留的 QUOTA-EQ 用量。
@dataclass(frozen=True)
class WindowUsage:
    """一个窗口桶中已确认和仍预留的 QUOTA-EQ 用量。"""

    # 准备 confirmed，作为当前流程的中间状态或输出数据。
    confirmed: Decimal
    # 准备 reserved，作为当前流程的中间状态或输出数据。
    reserved: Decimal

    # 业务意图：在数据类构造后校验并整理 方法 __post_init__ 的派生状态。
    def __post_init__(self) -> None:
        """在数据类构造后校验并整理 方法 __post_init__ 的派生状态。"""
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.confirmed, "confirmed")
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.reserved, "reserved")

    # 业务意图：返回确认用量与未过期预留用量之和。
    @property
    def total(self) -> Decimal:
        """返回确认用量与未过期预留用量之和。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.confirmed + self.reserved


# 业务意图：账户窗口预留及其结算、释放状态的不可变投影。
@dataclass(frozen=True)
class WindowReservation:
    """账户窗口预留及其结算、释放状态的不可变投影。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 policy_id，作为当前流程的中间状态或输出数据。
    policy_id: int
    # 准备 policy_version，作为当前流程的中间状态或输出数据。
    policy_version: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 window_type，作为当前流程的中间状态或输出数据。
    window_type: WindowType
    # 准备 window_started_at，作为当前流程的中间状态或输出数据。
    window_started_at: datetime
    # 准备 window_ends_at，作为当前流程的中间状态或输出数据。
    window_ends_at: datetime
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: Decimal
    # 准备 confirmed_quota_eq，作为当前流程的中间状态或输出数据。
    confirmed_quota_eq: Decimal
    # 准备 settlement_quality，作为当前流程的中间状态或输出数据。
    settlement_quality: str | None
    # 准备 overrun_quota_eq，作为当前流程的中间状态或输出数据。
    overrun_quota_eq: Decimal
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: str
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime
    # 准备 heartbeat_at，作为当前流程的中间状态或输出数据。
    heartbeat_at: datetime
    # 准备 settled_at，作为当前流程的中间状态或输出数据。
    settled_at: datetime | None
    # 准备 released_at，作为当前流程的中间状态或输出数据。
    released_at: datetime | None
    # 准备 created_at，作为当前流程的中间状态或输出数据。
    created_at: datetime
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验预留身份、时间桶、用量状态机和版本围栏字段。
    def __post_init__(self) -> None:
        """校验预留身份、时间桶、用量状态机和版本围栏字段。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.id, "reservation id")
        # 系统预留没有企业归属；企业预留必须携带正整数企业 ID。
        if self.enterprise_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.enterprise_id, "enterprise_id")
        # 调用 validate_scope_owner 完成当前阶段的外部交互或状态处理。
        validate_scope_owner(self.scope_key, self.enterprise_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.policy_id, "policy_id")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.policy_version, "policy_version")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.attempt_no, "attempt_no")
        # 根据 not isinstance(self.window_type, WindowType) 选择对应业务分支。
        if not isinstance(self.window_type, WindowType):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "window_type", WindowType(self.window_type))
        # 调用 utc_datetime 获取 window_started_at，供后续业务分支继续处理。
        window_started_at = utc_datetime(
            self.window_started_at,
            "window_started_at",
        )
        # 调用 utc_datetime 获取 window_ends_at，供后续业务分支继续处理。
        window_ends_at = utc_datetime(self.window_ends_at, "window_ends_at")
        # 预留只能落在正时长窗口内，避免负区间参与容量统计。
        if window_ends_at <= window_started_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("reservation window must be positive")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "window_started_at", window_started_at)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "window_ends_at", window_ends_at)
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.estimated_quota_eq, "estimated_quota_eq")
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.confirmed_quota_eq, "confirmed_quota_eq")
        # 调用 decimal_value 完成当前阶段的外部交互或状态处理。
        decimal_value(self.overrun_quota_eq, "overrun_quota_eq")
        # 超出部分只是已确认用量中的一部分，不能大于确认总量。
        if self.overrun_quota_eq > self.confirmed_quota_eq:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("overrun_quota_eq must not exceed confirmed_quota_eq")
        # 预留状态机：reserved -> settled / late_settled（确认已用额度）或
        # -> released / expired（责任归还）。终态不可再打开；late_settled 表示
        # 在释放/过期之后才到达的结算（仍计入已确认用量）。
        if self.status not in {"reserved", "settled", "released", "expired", "late_settled"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("reservation status is invalid")
        # 根据 self.status in {'settled', 'late_settled'} 选择对应业务分支。
        if self.status in {"settled", "late_settled"}:
            # 两种结算终态必须带有可识别的结算质量，供后续对账区分精确和估算值。
            if self.settlement_quality not in {
                "exact",
                "estimated",
                "pending_reconciliation",
            }:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("settled reservation quality is invalid")
        # 非结算状态不能携带确认用量、结算质量或超额事实，避免状态与金额矛盾。
        elif (
            self.confirmed_quota_eq != ZERO
            or self.overrun_quota_eq != ZERO
            or (
                self.settlement_quality is not None
                and not (self.status == "reserved" and self.settlement_quality == "pending")
            )
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("non-settled reservation cannot contain settlement facts")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "expires_at",
            utc_datetime(self.expires_at, "expires_at"),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "created_at",
            utc_datetime(self.created_at, "created_at"),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "heartbeat_at", utc_datetime(self.heartbeat_at, "heartbeat_at"))
        # 遍历 ('settled_at', 'released_at')，逐项执行当前集合的处理逻辑。
        for field_name in ("settled_at", "released_at"):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, field_name)
            # 终态时间可以为空；有值时统一到 UTC，供生命周期和回收逻辑比较。
            if value is not None:
                # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                object.__setattr__(self, field_name, utc_datetime(value, field_name))
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.version, "reservation version")

    # 业务意图：返回调用方确认或释放时必须回传的当前版本。
    @property
    def fence_token(self) -> int:
        """返回调用方确认或释放时必须回传的当前版本。"""

        # 围栏令牌：调用方在确认/释放时必须回传预留时读到的 version。若并发
        # 写入（如 TTL 超时回收）已先递增版本，落后调用方会被 CAS 守卫拒绝，
        # 从而不会覆盖更新的状态。
        return self.version


# 业务意图：规范化窗口到 Decimal 用量的映射并冻结其内容。
def _window_decimal_mapping(
    value: Mapping[WindowType, Decimal],
    field_name: str,
) -> Mapping[WindowType, Decimal]:
    """规范化窗口到 Decimal 用量的映射并冻结其内容。"""

    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized: dict[WindowType, Decimal] = {}
    # 逐项转换窗口枚举并校验用量；重复窗口会覆盖责任边界，因此直接报错。
    for raw_window, amount in value.items():
        # 准备 window，作为当前流程的中间状态或输出数据。
        window = raw_window if isinstance(raw_window, WindowType) else WindowType(raw_window)
        # 映射经枚举转换后仍可能出现语义重复的键，不能静默合并金额。
        if window in normalized:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(f"{field_name} contains a duplicate window")
        # 调用 decimal_value 获取 normalized[window]，供后续业务分支继续处理。
        normalized[window] = decimal_value(amount, f"{field_name}.{window.value}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return MappingProxyType(normalized)


# 业务意图：规范化窗口到版本围栏的映射并冻结其内容。
def _window_fence_mapping(
    value: Mapping[WindowType, int],
    field_name: str,
) -> Mapping[WindowType, int]:
    """规范化窗口到版本围栏的映射并冻结其内容。"""

    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized: dict[WindowType, int] = {}
    # 每个窗口必须携带一个独立的正版本号，供状态变更 CAS 校验。
    for raw_window, fence in value.items():
        # 准备 window，作为当前流程的中间状态或输出数据。
        window = raw_window if isinstance(raw_window, WindowType) else WindowType(raw_window)
        # 发生重复窗口时不选择任意一个版本，避免调用方使用错误围栏。
        if window in normalized:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(f"{field_name} contains a duplicate window")
        # 调用 positive_id 获取 normalized[window]，供后续业务分支继续处理。
        normalized[window] = positive_id(fence, f"{field_name}.{window.value}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return MappingProxyType(normalized)


# 业务意图：创建窗口预留时携带的作用域、估算用量、期限和策略版本。
@dataclass(frozen=True)
class ReserveWindowsCommand:
    """创建窗口预留时携带的作用域、估算用量、期限和策略版本。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: Mapping[WindowType, Decimal]
    # 准备 now，作为当前流程的中间状态或输出数据。
    now: datetime
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime
    # 调用 field 获取 expected_policy_versions，供后续业务分支继续处理。
    expected_policy_versions: Mapping[WindowType, int] = field(default_factory=dict)

    # 业务意图：校验预留命令身份、非空估算映射、时间顺序和策略围栏。
    def __post_init__(self) -> None:
        """校验预留命令身份、非空估算映射、时间顺序和策略围栏。"""

        # system 预留允许 enterprise_id 为空，企业作用域则由校验函数核对 ID。
        if self.enterprise_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.enterprise_id, "enterprise_id")
        # 调用 validate_scope_owner 完成当前阶段的外部交互或状态处理。
        validate_scope_owner(self.scope_key, self.enterprise_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.attempt_no, "attempt_no")
        # 调用 _window_decimal_mapping 获取 estimates，供后续业务分支继续处理。
        estimates = _window_decimal_mapping(self.estimated_quota_eq, "estimated_quota_eq")
        # 没有任何窗口就没有可执行的预留责任，避免写入空 bundle。
        if not estimates:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("estimated_quota_eq must not be empty")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "estimated_quota_eq", estimates)
        # 调用 utc_datetime 获取 now，供后续业务分支继续处理。
        now = utc_datetime(self.now, "now")
        # 调用 utc_datetime 获取 expires_at，供后续业务分支继续处理。
        expires_at = utc_datetime(self.expires_at, "expires_at")
        # 预留过期时刻必须晚于创建时刻，才能给等待和结算留下有效生命周期。
        if expires_at <= now:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("expires_at must be later than now")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "now", now)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "expires_at", expires_at)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "expected_policy_versions",
            _window_fence_mapping(
                self.expected_policy_versions,
                "expected_policy_versions",
            ),
        )


# 业务意图：确认窗口实际 QUOTA-EQ 用量并携带每个窗口的版本围栏。
@dataclass(frozen=True)
class ConfirmWindowsCommand:
    """确认窗口实际 QUOTA-EQ 用量并携带每个窗口的版本围栏。"""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 confirmed_quota_eq，作为当前流程的中间状态或输出数据。
    confirmed_quota_eq: Mapping[WindowType, Decimal]
    # 准备 reservation_fences，作为当前流程的中间状态或输出数据。
    reservation_fences: Mapping[WindowType, int]
    # 准备 now，作为当前流程的中间状态或输出数据。
    now: datetime
    # 准备 settlement_quality，作为当前流程的中间状态或输出数据。
    settlement_quality: str = "exact"

    # 业务意图：在数据类构造后校验并整理 方法 __post_init__ 的派生状态。
    def __post_init__(self) -> None:
        """在数据类构造后校验并整理 方法 __post_init__ 的派生状态。"""
        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.attempt_no, "attempt_no")
        # 调用 _window_decimal_mapping 获取 values，供后续业务分支继续处理。
        values = _window_decimal_mapping(self.confirmed_quota_eq, "confirmed_quota_eq")
        # 调用 _window_fence_mapping 获取 fences，供后续业务分支继续处理。
        fences = _window_fence_mapping(self.reservation_fences, "reservation_fences")
        # 结算金额与围栏必须覆盖同一批窗口，防止只结算部分责任。
        if not values or set(values) != set(fences):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("confirmed_quota_eq and reservation_fences must cover the same windows")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "confirmed_quota_eq", values)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "reservation_fences", fences)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "now", utc_datetime(self.now, "now"))
        # 质量值决定后续账务是否需要对账，不接受未定义的标记。
        if self.settlement_quality not in {
            "exact",
            "estimated",
            "pending_reconciliation",
        }:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("settlement_quality is invalid")


# 业务意图：释放未结算窗口预留时携带的身份、围栏和当前时间。
@dataclass(frozen=True)
class ReleaseWindowsCommand:
    """释放未结算窗口预留时携带的身份、围栏和当前时间。"""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 reservation_fences，作为当前流程的中间状态或输出数据。
    reservation_fences: Mapping[WindowType, int]
    # 准备 now，作为当前流程的中间状态或输出数据。
    now: datetime

    # 业务意图：在数据类构造后校验并整理 方法 __post_init__ 的派生状态。
    def __post_init__(self) -> None:
        """在数据类构造后校验并整理 方法 __post_init__ 的派生状态。"""
        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.attempt_no, "attempt_no")
        # 调用 _window_fence_mapping 获取 fences，供后续业务分支继续处理。
        fences = _window_fence_mapping(self.reservation_fences, "reservation_fences")
        # 释放命令至少要对应一个预留窗口，否则无法产生有效状态变更。
        if not fences:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("reservation_fences must not be empty")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "reservation_fences", fences)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "now", utc_datetime(self.now, "now"))


# 业务意图：一次尝试关联的窗口预留集合及幂等/降级标记。
@dataclass(frozen=True)
class ReservationBundle:
    """一次尝试关联的窗口预留集合及幂等/降级标记。"""

    # 准备 reservations，作为当前流程的中间状态或输出数据。
    reservations: tuple[WindowReservation, ...]
    # 准备 replayed，作为当前流程的中间状态或输出数据。
    replayed: bool
    # 准备 claim_degraded，作为当前流程的中间状态或输出数据。
    claim_degraded: bool = False

    # 业务意图：返回按窗口索引的当前版本，用于确认或释放 CAS。
    @property
    def fences(self) -> Mapping[WindowType, int]:
        """返回按窗口索引的当前版本，用于确认或释放 CAS。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return MappingProxyType({reservation.window_type: reservation.fence_token for reservation in self.reservations})


# 业务意图：窗口预留领域错误的基类，子类通过 code 暴露稳定错误码。
class WindowReservationError(RuntimeError):
    """窗口预留领域错误的基类，子类通过 code 暴露稳定错误码。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_RESERVATION_ERROR"


# 业务意图：定义类型 WindowCapacityExceededError 相关的领域状态、数据契约或服务边界。
class WindowCapacityExceededError(WindowReservationError):
    """定义类型 WindowCapacityExceededError 相关的领域状态、数据契约或服务边界。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_CAPACITY_EXCEEDED"

    # 业务意图：记录超限窗口及确认、预留、请求三类 QUOTA-EQ 数值。
    def __init__(
        self,
        window_type: WindowType,
        *,
        limit_value: Decimal,
        confirmed: Decimal,
        reserved: Decimal,
        requested: Decimal,
    ) -> None:
        """记录超限窗口及确认、预留、请求三类 QUOTA-EQ 数值。"""

        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.code)
        # 准备 self.window_type，作为当前流程的中间状态或输出数据。
        self.window_type = window_type
        # 准备 self.limit_value，作为当前流程的中间状态或输出数据。
        self.limit_value = limit_value
        # 准备 self.confirmed，作为当前流程的中间状态或输出数据。
        self.confirmed = confirmed
        # 准备 self.reserved，作为当前流程的中间状态或输出数据。
        self.reserved = reserved
        # 准备 self.requested，作为当前流程的中间状态或输出数据。
        self.requested = requested


# 业务意图：预留幂等事实或版本围栏与当前记录冲突。
class WindowReservationConflictError(WindowReservationError):
    """预留幂等事实或版本围栏与当前记录冲突。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_RESERVATION_CONFLICT"


# 业务意图：按请求和尝试未找到对应的窗口预留。
class WindowReservationNotFoundError(WindowReservationError):
    """按请求和尝试未找到对应的窗口预留。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_RESERVATION_NOT_FOUND"


# 业务意图：窗口预留已超过有效期限。
class WindowReservationExpiredError(WindowReservationError):
    """窗口预留已超过有效期限。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_RESERVATION_EXPIRED"


# 业务意图：调用方携带的策略版本不是当前版本。
class WindowPolicyFenceError(WindowReservationError):
    """调用方携带的策略版本不是当前版本。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_POLICY_FENCE_CONFLICT"


# 业务意图：上游重置规则不在当前窗口桶实现支持范围内。
class UnsupportedResetRuleError(WindowReservationError):
    """上游重置规则不在当前窗口桶实现支持范围内。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_RESET_RULE_UNSUPPORTED"


# 业务意图：窗口预留持久化层不可用。
class WindowRepositoryUnavailableError(WindowReservationError):
    """窗口预留持久化层不可用。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "WINDOW_REPOSITORY_UNAVAILABLE"


# 业务意图：可选抢占提示后端不可用；权威数据仍由数据库保存。
class ClaimBackendUnavailableError(RuntimeError):
    """可选抢占提示后端不可用；权威数据仍由数据库保存。"""

    # 执行当前业务语句，保持流程状态和副作用可追踪。
    pass


# 业务意图：可选竞争提示后端返回的短期 claim 标识。
@dataclass(frozen=True)
class ClaimHandle:
    """可选竞争提示后端返回的短期 claim 标识。"""

    # 准备 claim_id，作为当前流程的中间状态或输出数据。
    claim_id: str

    # 业务意图：校验 claim 标识可安全用于后端键或请求参数。
    def __post_init__(self) -> None:
        """校验 claim 标识可安全用于后端键或请求参数。"""

        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.claim_id, "claim_id")


# 业务意图：可选的 Redis 风格竞争提示；数据库仍是窗口预留的权威来源。
class WindowClaimAccelerator(Protocol):
    """可选的 Redis 风格竞争提示；数据库仍是窗口预留的权威来源。"""

    # 业务意图：尝试取得同一账户的竞争提示，后端不可用由实现决定是否降级。
    async def acquire(
        self,
        *,
        scope_key: str,
        account_id: int,
        request_id: str,
        attempt_no: int,
    ) -> ClaimHandle | None:
        """尝试取得同一账户的竞争提示，后端不可用由实现决定是否降级。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：释放已取得的竞争提示；该操作不替代数据库状态变更。
    async def release(self, handle: ClaimHandle) -> None:
        """释放已取得的竞争提示；该操作不替代数据库状态变更。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：绑定调用方工作单元的窗口预留持久化契约。
class WindowReservationRepository(Protocol):
    """绑定调用方工作单元的窗口预留持久化契约。"""

    # 业务意图：进入由调用方事务负责提交或回滚的预留临界区。
    def reservation_guard(self) -> AbstractAsyncContextManager[None]:
        """进入由调用方事务负责提交或回滚的预留临界区。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：锁定并读取账户窗口策略历史，供调用方选择最新版本。
    async def lock_policy_history(
        self,
        *,
        scope_key: str,
        account_id: int,
    ) -> tuple[WindowPolicy, ...]:
        """锁定并读取账户窗口策略历史，供调用方选择最新版本。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按请求尝试读取窗口预留，可选地加行锁。
    async def list_attempt_reservations(
        self,
        *,
        scope_key: str,
        request_id: str,
        attempt_no: int,
        for_update: bool,
    ) -> tuple[WindowReservation, ...]:
        """按请求尝试读取窗口预留，可选地加行锁。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：锁定窗口桶预留行并返回已确认与仍占用的 QUOTA-EQ。
    async def window_usage(
        self,
        *,
        scope_key: str,
        account_id: int,
        window_type: WindowType,
        bucket: WindowBucket,
        now: datetime,
        exclude_reservation_ids: Sequence[int] = (),
    ) -> WindowUsage:
        """锁定窗口桶预留行并返回已确认与仍占用的 QUOTA-EQ。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：插入一条 reserved 状态的窗口预留并返回其版本。
    async def insert_reservation(
        self,
        *,
        policy: WindowPolicy,
        bucket: WindowBucket,
        command: ReserveWindowsCommand,
        estimated_quota_eq: Decimal,
        expires_at: datetime,
    ) -> WindowReservation:
        """插入一条 reserved 状态的窗口预留并返回其版本。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按期望版本推进预留状态并返回递增版本的记录。
    async def transition_reservation(
        self,
        *,
        reservation: WindowReservation,
        expected_version: int,
        status: str,
        confirmed_quota_eq: Decimal,
        settlement_quality: str | None,
        overrun_quota_eq: Decimal,
        at: datetime,
    ) -> WindowReservation:
        """按期望版本推进预留状态并返回递增版本的记录。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：账户运行时限流/状态快照及其版本围栏。
@dataclass(frozen=True)
class AccountRuntimeSnapshot:
    """账户运行时限流/状态快照及其版本围栏。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 rate_limited_until，作为当前流程的中间状态或输出数据。
    rate_limited_until: datetime | None
    # 准备 reason，作为当前流程的中间状态或输出数据。
    reason: str | None
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验快照的作用域、账户标识、可选限流时间和版本。
    def __post_init__(self) -> None:
        """校验快照的作用域、账户标识、可选限流时间和版本。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.id, "runtime state id")
        # 企业 ID 为空表示系统范围；有值时必须是正整数。
        if self.enterprise_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.enterprise_id, "enterprise_id")
        # 调用 validate_scope_owner 完成当前阶段的外部交互或状态处理。
        validate_scope_owner(self.scope_key, self.enterprise_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 没有 rate_limited_until 表示当前未设置限流截止时间；有值则统一为 UTC。
        if self.rate_limited_until is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "rate_limited_until",
                utc_datetime(
                    self.rate_limited_until,
                    "rate_limited_until",
                ),
            )
        # 根据 self.reason is not None 选择对应业务分支。
        if self.reason is not None:
            # reason 只允许稳定短码，避免把不可控描述写入状态快照。
            safe_code(self.reason, "runtime reason")
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.version, "runtime version")


# 业务意图：账户级并发租约的审计记录行。
@dataclass(frozen=True)
class AccountLeaseRecord:
    """账户级并发租约的审计记录行。

    生命周期用时间戳而非状态列编码：
      acquired（获取）  -> expires_at > now 且 released_at 为 None 时为活跃；
      renewed（续期）  -> heartbeat_lease 递增版本并顺延 expires_at；
      released（释放） -> release_lease 写入 released_at；
      expired（超时）  -> 超过 expires_at 仍无心跳，由 recover_expired_leases
                          回收（把 released_at 记为回收时间）。
    每次跳转都是版本围栏写；租约只有在活跃时才是合法围栏，即
    ``is_active_at`` 所强制的不变式。
    """

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 lease_id，作为当前流程的中间状态或输出数据。
    lease_id: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 acquired_at，作为当前流程的中间状态或输出数据。
    acquired_at: datetime
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime
    # 准备 heartbeat_at，作为当前流程的中间状态或输出数据。
    heartbeat_at: datetime | None
    # 准备 released_at，作为当前流程的中间状态或输出数据。
    released_at: datetime | None
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验租约时间线、作用域、尝试身份和版本字段。
    def __post_init__(self) -> None:
        """校验租约时间线、作用域、尝试身份和版本字段。"""

        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.id, "lease record id")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.lease_id)
        # 根据 self.enterprise_id is not None 选择对应业务分支。
        if self.enterprise_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.enterprise_id, "enterprise_id")
        # 调用 validate_scope_owner 完成当前阶段的外部交互或状态处理。
        validate_scope_owner(self.scope_key, self.enterprise_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.attempt_no, "attempt_no")
        # 调用 utc_datetime 获取 acquired_at，供后续业务分支继续处理。
        acquired_at = utc_datetime(self.acquired_at, "acquired_at")
        # 调用 utc_datetime 获取 expires_at，供后续业务分支继续处理。
        expires_at = utc_datetime(self.expires_at, "expires_at")
        # 过期必须晚于获取，才能形成可占用的租约生命周期。
        if expires_at <= acquired_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("lease expiry must follow acquisition")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "acquired_at", acquired_at)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "expires_at", expires_at)
        # 遍历 ('heartbeat_at', 'released_at')，逐项执行当前集合的处理逻辑。
        for field_name in ("heartbeat_at", "released_at"):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, field_name)
            # 心跳/释放时间都是可选终态事实；有值时统一为 UTC。
            if value is not None:
                # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                object.__setattr__(
                    self,
                    field_name,
                    utc_datetime(value, field_name),
                )
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.version, "lease record version")

    # 业务意图：判断指定时刻租约是否仍未释放且未过期。
    def is_active_at(self, at: datetime) -> bool:
        """判断指定时刻租约是否仍未释放且未过期。"""

        # 不变式：未释放且未过期，意味着租约仍占着一个并发槽位，仍可心跳续期。
        at = utc_datetime(at, "at")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.released_at is None and self.expires_at > at


# 业务意图：申请账户并发槽位和对应数据库审计租约的命令。
@dataclass(frozen=True)
class AcquireAccountLeaseCommand:
    """申请账户并发槽位和对应数据库审计租约的命令。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int | None
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 attempt_no，作为当前流程的中间状态或输出数据。
    attempt_no: int
    # 准备 lease_id，作为当前流程的中间状态或输出数据。
    lease_id: str
    # 准备 max_concurrency，作为当前流程的中间状态或输出数据。
    max_concurrency: int
    # 准备 now，作为当前流程的中间状态或输出数据。
    now: datetime
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime

    # 业务意图：校验租约身份、作用域、并发上限和获取/过期时间顺序。
    def __post_init__(self) -> None:
        """校验租约身份、作用域、并发上限和获取/过期时间顺序。"""

        # 根据 self.enterprise_id is not None 选择对应业务分支。
        if self.enterprise_id is not None:
            # 调用 positive_id 完成当前阶段的外部交互或状态处理。
            positive_id(self.enterprise_id, "enterprise_id")
        # 调用 validate_scope_owner 完成当前阶段的外部交互或状态处理。
        validate_scope_owner(self.scope_key, self.enterprise_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.attempt_no, "attempt_no")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.lease_id)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.max_concurrency, "max_concurrency")
        # 调用 utc_datetime 获取 now，供后续业务分支继续处理。
        now = utc_datetime(self.now, "now")
        # 调用 utc_datetime 获取 expires_at，供后续业务分支继续处理。
        expires_at = utc_datetime(self.expires_at, "expires_at")
        # 过期时间必须晚于当前时间，避免一取得就被视为不可用。
        if expires_at <= now:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("lease expires_at must be later than now")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "now", now)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "expires_at", expires_at)


# 业务意图：Redis 槽位后端返回的租约 claim 和版本围栏。
@dataclass(frozen=True)
class AccountLeaseSlotClaim:
    """Redis 槽位后端返回的租约 claim 和版本围栏。"""

    # 准备 claim_id，作为当前流程的中间状态或输出数据。
    claim_id: str
    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 lease_id，作为当前流程的中间状态或输出数据。
    lease_id: str
    # 准备 expires_at，作为当前流程的中间状态或输出数据。
    expires_at: datetime
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验 claim、账户、租约、过期时间和版本。
    def __post_init__(self) -> None:
        """校验 claim、账户、租约、过期时间和版本。"""

        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.claim_id, "claim_id")
        # 调用 scope_key 完成当前阶段的外部交互或状态处理。
        scope_key(self.scope_key)
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.account_id, "account_id")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.lease_id)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "expires_at",
            utc_datetime(self.expires_at, "expires_at"),
        )
        # 调用 positive_id 完成当前阶段的外部交互或状态处理。
        positive_id(self.version, "slot claim version")


# 业务意图：槽位申请结果：成功返回 claim，容量不足返回可重试时间。
@dataclass(frozen=True)
class AccountLeaseSlotAcquireResult:
    """槽位申请结果：成功返回 claim，容量不足返回可重试时间。"""

    # 准备 claim，作为当前流程的中间状态或输出数据。
    claim: AccountLeaseSlotClaim | None
    # 准备 retry_at，作为当前流程的中间状态或输出数据。
    retry_at: datetime | None

    # 业务意图：确保成功 claim 与容量重试时间不会同时出现，并规范化 retry_at。
    def __post_init__(self) -> None:
        """确保成功 claim 与容量重试时间不会同时出现，并规范化 retry_at。"""

        # 一个结果只能表达成功或等待容量释放，二者同时存在会让上层无法选择路径。
        if self.claim is not None and self.retry_at is not None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("successful slot acquisition cannot have retry_at")
        # 根据 self.retry_at is not None 选择对应业务分支。
        if self.retry_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(
                self,
                "retry_at",
                utc_datetime(self.retry_at, "retry_at"),
            )


# 业务意图：数据库租约记录与分布式槽位 claim 的绑定结果。
@dataclass(frozen=True)
class AccountLeaseGrant:
    """数据库租约记录与分布式槽位 claim 的绑定结果。"""

    # 准备 record，作为当前流程的中间状态或输出数据。
    record: AccountLeaseRecord
    # 准备 slot_claim，作为当前流程的中间状态或输出数据。
    slot_claim: AccountLeaseSlotClaim
    # 准备 replayed，作为当前流程的中间状态或输出数据。
    replayed: bool = False


# 业务意图：账户租约操作的错误基类。
class AccountLeaseError(RuntimeError):
    """账户租约操作的错误基类。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_LEASE_ERROR"


# 业务意图：定义类型 AccountLeaseCapacityError 相关的领域状态、数据契约或服务边界。
class AccountLeaseCapacityError(AccountLeaseError):
    """定义类型 AccountLeaseCapacityError 相关的领域状态、数据契约或服务边界。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_LEASE_CAPACITY_EXHAUSTED"

    # 业务意图：携带最早可重试时间；缺失时表示后端未提供该时间。
    def __init__(self, retry_at: datetime | None = None) -> None:
        """携带最早可重试时间；缺失时表示后端未提供该时间。"""

        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.code)
        # retry_at 是当前最早到期槽位的过期时刻，即最早可能出现空槽的时间；
        # 调用方（如 AccountSlotWaiter）据此等待/重试，避免无间隔忙轮询。
        self.retry_at = utc_datetime(retry_at, "retry_at") if retry_at is not None else None


# 业务意图：跨进程槽位后端不可用，调用方应按 fail-closed 处理。
class AccountLeaseBackendUnavailableError(AccountLeaseError):
    """跨进程槽位后端不可用，调用方应按 fail-closed 处理。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_LEASE_BACKEND_UNAVAILABLE"


# 业务意图：租约幂等事实或数据库状态发生冲突。
class AccountLeaseConflictError(AccountLeaseError):
    """租约幂等事实或数据库状态发生冲突。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_LEASE_CONFLICT"


# 业务意图：调用方携带的租约版本或活动状态已过期。
class AccountLeaseFenceError(AccountLeaseConflictError):
    """调用方携带的租约版本或活动状态已过期。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "ACCOUNT_LEASE_FENCE_CONFLICT"


# 业务意图：权威的跨进程并发槽位；不可用时必须 fail-closed。
class AccountLeaseSlotBackend(Protocol):
    """权威的跨进程并发槽位；不可用时必须 fail-closed。"""

    async def read_claim(
        self, *, scope_key: str, account_id: int, lease_id: str, now: datetime
    ) -> AccountLeaseSlotClaim:
        """Read an existing active claim without acquiring a slot or extending its TTL."""
        # Callers must own the corresponding database lease lock; heartbeat still compares the returned fence.
        ...

    # 业务意图：按账户并发上限取得槽位，或返回容量释放时间。
    async def acquire(
        self,
        command: AcquireAccountLeaseCommand,
    ) -> AccountLeaseSlotAcquireResult:
        """按账户并发上限取得槽位，或返回容量释放时间。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：使用期望版本续期槽位并返回递增版本的 claim。
    async def heartbeat(
        self,
        *,
        claim: AccountLeaseSlotClaim,
        expected_version: int,
        now: datetime,
        expires_at: datetime,
    ) -> AccountLeaseSlotClaim:
        """使用期望版本续期槽位并返回递增版本的 claim。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：使用期望版本释放槽位；旧 claim 应被围栏拒绝。
    async def release(
        self,
        *,
        claim: AccountLeaseSlotClaim,
        expected_version: int,
        now: datetime,
    ) -> None:
        """使用期望版本释放槽位；旧 claim 应被围栏拒绝。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：绑定调用方工作单元的租约审计持久化契约。
class AccountLeaseRepository(Protocol):
    """绑定调用方工作单元的租约审计持久化契约。"""

    # 业务意图：进入由调用方事务提交或回滚的租约临界区。
    def lease_guard(self) -> AbstractAsyncContextManager[None]:
        """进入由调用方事务提交或回滚的租约临界区。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按作用域、请求和尝试读取租约，可选地加行锁。
    async def get_attempt_lease(
        self,
        *,
        scope_key: str,
        request_id: str,
        attempt_no: int,
        for_update: bool,
    ) -> AccountLeaseRecord | None:
        """按作用域、请求和尝试读取租约，可选地加行锁。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按作用域和 lease_id 读取租约，可选地加行锁。
    async def get_lease(
        self,
        *,
        scope_key: str,
        lease_id: str,
        for_update: bool,
    ) -> AccountLeaseRecord | None:
        """按作用域和 lease_id 读取租约，可选地加行锁。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：在调用方工作单元中写入一条初始版本为 1 的审计租约。
    async def insert_lease(
        self,
        command: AcquireAccountLeaseCommand,
    ) -> AccountLeaseRecord:
        """在调用方工作单元中写入一条初始版本为 1 的审计租约。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按期望版本顺延数据库租约并递增版本。
    async def heartbeat_lease(
        self,
        *,
        record: AccountLeaseRecord,
        expected_version: int,
        now: datetime,
        expires_at: datetime,
    ) -> AccountLeaseRecord:
        """按期望版本顺延数据库租约并递增版本。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按期望版本写入释放时间并递增版本。
    async def release_lease(
        self,
        *,
        record: AccountLeaseRecord,
        expected_version: int,
        now: datetime,
    ) -> AccountLeaseRecord:
        """按期望版本写入释放时间并递增版本。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：锁定并回收账户下已过期且未释放的租约。
    async def recover_expired_leases(
        self,
        *,
        scope_key: str,
        account_id: int,
        now: datetime,
    ) -> tuple[AccountLeaseRecord, ...]:
        """锁定并回收账户下已过期且未释放的租约。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...
