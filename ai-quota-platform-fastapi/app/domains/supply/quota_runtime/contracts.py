"""额度来源、观测与投影的安全契约（Secret-safe contracts）。

The runtime models native resources exactly as they are observed.  A balance
source may return several currencies and a rolling-window source may return
only the windows exposed by the provider.  Missing resources are never padded
with zeroes or synthetic ``unknown`` windows.

中文说明：运行时按上游实际暴露的原生资源建模，不补零、不伪造 unknown 窗口。
本模块只定义不变数据结构与校验，不执行冻结/扣减/台账写入。
"""

# 模块说明：实现 contracts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping 依赖，使 contracts 使用标准接口完成其职责
from collections.abc import Mapping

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

# 装配 Any, Protocol 依赖，使 contracts 使用标准接口完成其职责
from typing import Any, Protocol

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_datetime as utc_datetime

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import positive_int as _positive_int


# 调用 compile 获取 _CODE_RE，供后续业务分支继续处理。
_CODE_RE = re.compile(r"[a-z][a-z0-9_.:-]{0,127}")
# 调用 compile 获取 _RESOURCE_CODE_RE，供后续业务分支继续处理。
_RESOURCE_CODE_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,127}")
# 调用 compile 获取 _UNIT_RE，供后续业务分支继续处理。
_UNIT_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,23}")
# 调用 compile 获取 _SCOPE_KEY_RE，供后续业务分支继续处理。
_SCOPE_KEY_RE = re.compile(r"(?:system|enterprise:[1-9][0-9]*)")
# 调用 frozenset 获取 _SENSITIVE_PARTS，供后续业务分支继续处理。
_SENSITIVE_PARTS = frozenset({"authorization", "cookie", "credential", "password", "private_key", "secret", "token"})

# 属性/元数据键中若出现这些片段则拒绝，避免把敏感信息写入可持久层


def _bounded_int(value: object, field_name: str, *, minimum: int, maximum: int) -> int:
    """校验落在 [minimum, maximum] 的整数（排除 bool）."""
    # 传输超时和响应上限必须是明确整数且处于调用方声明的闭区间。
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be between {minimum} and {maximum}")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验小写等典型 code 标识.
def _code(value: object, field_name: str) -> str:
    """校验小写等典型 code 标识."""
    # code 只接受预定义正则允许的规范字符串，防止把任意文本当作稳定键。
    if not isinstance(value, str) or not _CODE_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a canonical code")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验资源 code（允许大小写与常见分隔符）.
def _resource_code(value: object, field_name: str) -> str:
    """校验资源 code（允许大小写与常见分隔符）."""
    # 原生资源 code 允许大小写，但仍必须符合长度和字符边界。
    if not isinstance(value, str) or not _RESOURCE_CODE_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a canonical resource code")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：正规化并校验可安全存储的键值映射（拒绝敏感键/控制字符）.
def _safe_values(
    value: Mapping[str, str | int | bool | Decimal | None],
    *,
    field_name: str,
) -> Mapping[str, str | int | bool | Decimal | None]:
    """正规化并校验可安全存储的键值映射（拒绝敏感键/控制字符）.

    Args:
        value: 原始映射。
        field_name: 字段路径名，用于报错。

    Returns:
        只读 MappingProxyType。

    Raises:
        ValueError: 键或值不安全/不支持。
    """
    # 准备 normalized，作为当前流程的中间状态或输出数据。
    normalized: dict[str, str | int | bool | Decimal | None] = {}
    # 逐项规范化键和值；最终包装为只读映射，防止持久化前后被调用方继续修改。
    for key, item in value.items():
        # 调用 _code 获取 canonical，供后续业务分支继续处理。
        canonical = _code(key, f"{field_name} key")
        # 敏感片段出现在键名中时拒绝写入，避免 token/secret 等内容进入可持久化 attributes。
        if set(re.split(r"[_.:-]", canonical)) & _SENSITIVE_PARTS:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(f"{field_name} contains a sensitive key")
        # Decimal 允许保留精度，但 NaN/Infinity 不能进入可序列化的业务状态。
        if isinstance(item, Decimal):
            # 非有限金额无法参与可靠比较和持久化，必须在边界处拒绝。
            if not item.is_finite():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{field_name} contains a non-finite decimal")
        # 根据 isinstance(item, str) 选择对应业务分支。
        elif isinstance(item, str):
            # 字符串长度和控制字符都受限，防止元数据膨胀或污染日志/响应。
            if len(item) > 255 or any(ord(character) < 0x20 for character in item):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{field_name} contains an unsafe string")
        # 根据 not isinstance(item, (bool, int)) and item is not None 选择对应业务分支。
        elif not isinstance(item, (bool, int)) and item is not None:
            # 除 bool/int/Decimal/str/None 外的对象没有稳定的安全序列化契约。
            raise ValueError(f"{field_name} contains an unsupported value")
        # 准备 normalized[canonical]，作为当前流程的中间状态或输出数据。
        normalized[canonical] = item
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return MappingProxyType(normalized)


# 业务意图：窗口/资源类型：滚动窗口或预付余额.
class QuotaWindowType(StrEnum):
    """窗口/资源类型：滚动窗口或预付余额."""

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


# 准备 STANDARD_WINDOWS，作为当前流程的中间状态或输出数据。
STANDARD_WINDOWS = (
    # 标准滚动窗口集（不含 balance）
    QuotaWindowType.FIVE_HOUR,
    QuotaWindowType.WEEKLY,
    QuotaWindowType.MONTHLY,
)


# 业务意图：资源可用性状态（含陈旧/凭据失效等观测态）.
class QuotaWindowStatus(StrEnum):
    """资源可用性状态（含陈旧/凭据失效等观测态）."""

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


# 业务意图：主动采集的稳定触发原因。
class QuotaFetchReason(StrEnum):
    """主动采集的稳定触发原因。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 CONNECTION_TEST，作为当前流程的中间状态或输出数据。
    CONNECTION_TEST = "connection_test"
    # 准备 SCHEDULED，作为当前流程的中间状态或输出数据。
    SCHEDULED = "scheduled"
    # 准备 MANUAL，作为当前流程的中间状态或输出数据。
    MANUAL = "manual"


# 业务意图：观测数据来源渠道.
class QuotaObservationSource(StrEnum):
    """观测数据来源渠道."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 ACTIVE_HTTP，作为当前流程的中间状态或输出数据。
    ACTIVE_HTTP = "active_http"
    # 仅保留历史观测来源标识；当前运行时不再采集响应头额度。
    RESPONSE_HEADER = "response_header"
    # 准备 MANUAL，作为当前流程的中间状态或输出数据。
    MANUAL = "manual"


# 业务意图：数据质量：精确/部分/推导/手工/未知.
class QuotaDataQuality(StrEnum):
    """数据质量：精确/部分/推导/手工/未知."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 EXACT，作为当前流程的中间状态或输出数据。
    EXACT = "exact"
    # 准备 PARTIAL，作为当前流程的中间状态或输出数据。
    PARTIAL = "partial"
    # 准备 DERIVED，作为当前流程的中间状态或输出数据。
    DERIVED = "derived"
    # 准备 MANUAL，作为当前流程的中间状态或输出数据。
    MANUAL = "manual"
    # 准备 UNKNOWN，作为当前流程的中间状态或输出数据。
    UNKNOWN = "unknown"


# 业务意图：单次观测总体结果状态.
class QuotaObservationStatus(StrEnum):
    """单次观测总体结果状态."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 SUCCEEDED，作为当前流程的中间状态或输出数据。
    SUCCEEDED = "succeeded"
    # 准备 PARTIAL，作为当前流程的中间状态或输出数据。
    PARTIAL = "partial"
    # 准备 FAILED，作为当前流程的中间状态或输出数据。
    FAILED = "failed"
    # 准备 RATE_LIMITED，作为当前流程的中间状态或输出数据。
    RATE_LIMITED = "rate_limited"
    # 准备 CREDENTIAL_INVALID，作为当前流程的中间状态或输出数据。
    CREDENTIAL_INVALID = "credential_invalid"


# 业务意图：失败分类，供重试策略与告警聚合.
class QuotaErrorCategory(StrEnum):
    """失败分类，供重试策略与告警聚合."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 AUTHENTICATION，作为当前流程的中间状态或输出数据。
    AUTHENTICATION = "authentication"
    # 准备 AUTHORIZATION，作为当前流程的中间状态或输出数据。
    AUTHORIZATION = "authorization"
    # 准备 RATE_LIMITED，作为当前流程的中间状态或输出数据。
    RATE_LIMITED = "rate_limited"
    # 准备 TIMEOUT，作为当前流程的中间状态或输出数据。
    TIMEOUT = "timeout"
    # 准备 TRANSPORT，作为当前流程的中间状态或输出数据。
    TRANSPORT = "transport"
    # 准备 UPSTREAM_SERVER，作为当前流程的中间状态或输出数据。
    UPSTREAM_SERVER = "upstream_server"
    # 准备 PROTOCOL，作为当前流程的中间状态或输出数据。
    PROTOCOL = "protocol"
    # 准备 RESPONSE_TOO_LARGE，作为当前流程的中间状态或输出数据。
    RESPONSE_TOO_LARGE = "response_too_large"
    # 准备 SECURITY，作为当前流程的中间状态或输出数据。
    SECURITY = "security"
    # 准备 CONFIGURATION，作为当前流程的中间状态或输出数据。
    CONFIGURATION = "configuration"


# 业务意图：公共额度组件支持的采集模式。
class QuotaAcquisitionMode(StrEnum):
    """公共额度组件只支持主动 HTTP 查询。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 ACTIVE_HTTP，作为当前流程的中间状态或输出数据。
    ACTIVE_HTTP = "active_http"


# 业务意图：资源模式：预付余额或滚动额度窗口.
class QuotaResourceMode(StrEnum):
    """资源模式：预付余额或滚动额度窗口."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 PREPAID_BALANCE，作为当前流程的中间状态或输出数据。
    PREPAID_BALANCE = "prepaid_balance"
    # 准备 QUOTA_WINDOWS，作为当前流程的中间状态或输出数据。
    QUOTA_WINDOWS = "quota_windows"


# 业务意图：主动拉取时的鉴权方案.
class QuotaAuthScheme(StrEnum):
    """主动拉取时的鉴权方案."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 NONE，作为当前流程的中间状态或输出数据。
    NONE = "none"
    # 准备 BEARER_API_KEY，作为当前流程的中间状态或输出数据。
    BEARER_API_KEY = "bearer_api_key"
    # 准备 X_API_KEY，作为当前流程的中间状态或输出数据。
    X_API_KEY = "x_api_key"


# 业务意图：不含明文密钥的凭据句柄；scope + id + purpose + version.
@dataclass(frozen=True)
class QuotaCredentialHandle:
    """不含明文密钥的凭据句柄；scope + id + purpose + version."""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 credential_id，作为当前流程的中间状态或输出数据。
    credential_id: int
    # 准备 purpose，作为当前流程的中间状态或输出数据。
    purpose: str
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int

    # 业务意图：校验 scope_key/purpose/id/version.
    def __post_init__(self) -> None:
        """校验 scope_key/purpose/id/version."""
        # 凭据句柄只携带非敏感定位信息；scope、用途、ID 和版本都必须满足稳定格式。
        if not isinstance(self.scope_key, str) or not _SCOPE_KEY_RE.fullmatch(self.scope_key):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential scope_key is invalid")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.credential_id, "credential_id")
        # 调用 _code 完成当前阶段的外部交互或状态处理。
        _code(self.purpose, "credential purpose")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.version, "credential version")


# 业务意图：一次采集目标账户（含外部 ID 与可选凭据句柄）.
@dataclass(frozen=True)
class AccountQuotaTarget:
    """一次采集目标账户（含外部 ID 与可选凭据句柄）."""

    # 准备 scope_key，作为当前流程的中间状态或输出数据。
    scope_key: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 external_account_id，作为当前流程的中间状态或输出数据。
    external_account_id: str
    # 准备 credential_handle，作为当前流程的中间状态或输出数据。
    credential_handle: QuotaCredentialHandle | None

    # 业务意图：校验范围、账户 ID 与外部 ID，并校验凭据范围一致.
    def __post_init__(self) -> None:
        """校验范围、账户 ID 与外部 ID，并校验凭据范围一致."""
        # scope_key 必须是 system 或 enterprise:<positive-id>，否则不能建立租户边界。
        if not isinstance(self.scope_key, str) or not _SCOPE_KEY_RE.fullmatch(self.scope_key):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("account scope_key is invalid")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.account_id, "account_id")
        # 外部 ID 需为非空、长度受限且无控制字符，以便安全放入请求模板。
        if (
            not isinstance(self.external_account_id, str)
            or not self.external_account_id.strip()
            or len(self.external_account_id) > 255
            or any(ord(character) < 0x20 for character in self.external_account_id)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("external_account_id is invalid")
        # 凭据句柄存在时必须属于同一 scope，禁止跨企业读取密钥。
        if self.credential_handle is not None and self.credential_handle.scope_key != self.scope_key:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("credential handle scope does not match account scope")


# 业务意图：资源稳定键：window_type + native_resource_code.
@dataclass(frozen=True, order=True)
class QuotaResourceKey:
    """资源稳定键：window_type + native_resource_code."""

    # 准备 window_type，作为当前流程的中间状态或输出数据。
    window_type: QuotaWindowType
    # 准备 native_resource_code，作为当前流程的中间状态或输出数据。
    native_resource_code: str

    # 业务意图：规范化 window_type 与 native_resource_code.
    def __post_init__(self) -> None:
        """规范化 window_type 与 native_resource_code."""
        # 允许边界输入 enum 的底层值，但最终领域对象必须保存 QuotaWindowType。
        if not isinstance(self.window_type, QuotaWindowType):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "window_type", QuotaWindowType(self.window_type))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "native_resource_code",
            _resource_code(self.native_resource_code, "native_resource_code"),
        )


# 业务意图：单资源/窗口在某时刻的不变快照.
@dataclass(frozen=True)
class QuotaWindowSnapshot:
    """单资源/窗口在某时刻的不变快照.

    数值字段需满足 limit = used + remaining（三者都存在时）；
    stale_at 不得早于 observed_at。
    """

    # 准备 window_type，作为当前流程的中间状态或输出数据。
    window_type: QuotaWindowType
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: QuotaWindowStatus
    # 准备 limit_value，作为当前流程的中间状态或输出数据。
    limit_value: Decimal | None
    # 准备 used_value，作为当前流程的中间状态或输出数据。
    used_value: Decimal | None
    # 准备 remaining_value，作为当前流程的中间状态或输出数据。
    remaining_value: Decimal | None
    # 准备 utilization，作为当前流程的中间状态或输出数据。
    utilization: Decimal | None
    # 准备 unit，作为当前流程的中间状态或输出数据。
    unit: str | None
    # 准备 reset_at，作为当前流程的中间状态或输出数据。
    reset_at: datetime | None
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 准备 stale_at，作为当前流程的中间状态或输出数据。
    stale_at: datetime
    # 准备 source，作为当前流程的中间状态或输出数据。
    source: QuotaObservationSource
    # 准备 quality，作为当前流程的中间状态或输出数据。
    quality: QuotaDataQuality
    # 准备 native_resource_code，作为当前流程的中间状态或输出数据。
    native_resource_code: str | None = None
    # 调用 field 获取 attributes，供后续业务分支继续处理。
    attributes: Mapping[str, str | int | bool | Decimal | None] = field(default_factory=dict)

    # 业务意图：校验枚举/时间序/数值一致性与安全 attributes.
    def __post_init__(self) -> None:
        """校验枚举/时间序/数值一致性与安全 attributes."""
        # 逐项把外部字符串转换为领域枚举，后续状态判断只依赖受控值。
        if not isinstance(self.window_type, QuotaWindowType):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "window_type", QuotaWindowType(self.window_type))
        # status/source/quality 同样统一为枚举，避免字符串拼写差异绕过不变量。
        if not isinstance(self.status, QuotaWindowStatus):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "status", QuotaWindowStatus(self.status))
        # 根据 not isinstance(self.source, QuotaObservationSource) 选择对应业务分支。
        if not isinstance(self.source, QuotaObservationSource):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "source", QuotaObservationSource(self.source))
        # 根据 not isinstance(self.quality, QuotaDataQuality) 选择对应业务分支。
        if not isinstance(self.quality, QuotaDataQuality):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "quality", QuotaDataQuality(self.quality))
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = self.native_resource_code
        # 未提供原生 code 时以窗口类型值作为稳定默认键；显式 code 则保留供应商语义。
        if code is None:
            # 准备 code，作为当前流程的中间状态或输出数据。
            code = self.window_type.value
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "native_resource_code", _resource_code(code, "native_resource_code"))
        # 调用 utc_datetime 获取 observed_at，供后续业务分支继续处理。
        observed_at = utc_datetime(self.observed_at, "observed_at")
        # 调用 utc_datetime 获取 stale_at，供后续业务分支继续处理。
        stale_at = utc_datetime(self.stale_at, "stale_at")
        # stale_at 不能早于观测时刻，否则 freshness 判断会在数据刚产生时立即失效。
        if stale_at < observed_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("stale_at must not precede observed_at")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "observed_at", observed_at)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "stale_at", stale_at)
        # reset_at 是可选官方时间；存在时统一到 UTC，不存在时保持 None 表示未提供。
        if self.reset_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "reset_at", utc_datetime(self.reset_at, "reset_at"))
        # 对 limit/used/remaining 逐字段校验有限非负 Decimal，允许上游明确缺失为 None。
        for name in ("limit_value", "used_value", "remaining_value"):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, name)
            # 当前字段存在但不是有限非负 Decimal 时，不能参与 limit=used+remaining 关系。
            if value is not None and (not isinstance(value, Decimal) or not value.is_finite() or value < 0):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{name} must be a non-negative finite Decimal")
        # utilization 存在时必须是 [0, 1] 的有限已用比例，不能把百分数直接混入该字段。
        if self.utilization is not None and (
            not isinstance(self.utilization, Decimal)
            or not self.utilization.is_finite()
            or not Decimal("0") <= self.utilization <= Decimal("1")
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("utilization must be between zero and one")
        # 调用 any 获取 quantitative，供后续业务分支继续处理。
        quantitative = any(value is not None for value in (self.limit_value, self.used_value, self.remaining_value))
        # 只要有任一数量值，就必须提供符合格式的 unit；三者都缺失时 unit 反而必须为空。
        if quantitative:
            # 有数量值却缺少合法 unit 时无法解释其单位，拒绝构造快照。
            if not isinstance(self.unit, str) or not _UNIT_RE.fullmatch(self.unit):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("unit is required for quantitative resource values")
        # 根据 self.unit is not None 选择对应业务分支。
        elif self.unit is not None:
            # 全部数量未知时不允许留下看似有意义的 unit，避免误导消费方。
            raise ValueError("unit must be None when all quantitative values are unknown")
        # 上游各字段独立报告，允许供应商舍入或定义差异，不在本地补算或校正。
        # manual source 必须明确标记为 manual quality；其他来源不能伪装成手工数据。
        if self.source is QuotaObservationSource.MANUAL:
            # 手工来源若没有 manual quality，会把人工输入误当作官方精确数据。
            if self.quality is not QuotaDataQuality.MANUAL:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("manual source requires manual quality")
        # 根据 self.quality is QuotaDataQuality.MANUAL 选择对应业务分支。
        elif self.quality is QuotaDataQuality.MANUAL:
            # 非 manual 来源携带 manual quality 时来源和质量定义相互矛盾。
            raise ValueError("manual quality requires manual source")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "attributes",
            _safe_values(self.attributes, field_name="resource attributes"),
        )

    # 业务意图：返回该快照对应的资源键.
    @property
    def key(self) -> QuotaResourceKey:
        """返回该快照对应的资源键."""
        # __post_init__ 已保证 native_resource_code 非空；断言保护该内部不变量后构造稳定键。
        assert self.native_resource_code is not None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return QuotaResourceKey(self.window_type, self.native_resource_code)

    # 业务意图：构造无数值的 UNKNOWN 快照（仅用于显式标记未知，不用于填补缺失资源）.
    @classmethod
    def unknown(
        cls,
        window_type: QuotaWindowType,
        *,
        native_resource_code: str | None = None,
        observed_at: datetime,
        stale_at: datetime,
        source: QuotaObservationSource,
    ) -> QuotaWindowSnapshot:
        """构造无数值的 UNKNOWN 快照（仅用于显式标记未知，不用于填补缺失资源）."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            window_type=window_type,
            native_resource_code=native_resource_code,
            status=QuotaWindowStatus.UNKNOWN,
            limit_value=None,
            used_value=None,
            remaining_value=None,
            utilization=None,
            unit=None,
            reset_at=None,
            observed_at=observed_at,
            stale_at=stale_at,
            source=source,
            quality=QuotaDataQuality.UNKNOWN,
        )


# 业务意图：观测失败详情：分类、安全 code、可重试性与安全 details.
@dataclass(frozen=True)
class QuotaFailure:
    """观测失败详情：分类、安全 code、可重试性与安全 details."""

    # 准备 category，作为当前流程的中间状态或输出数据。
    category: QuotaErrorCategory
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 retryable，作为当前流程的中间状态或输出数据。
    retryable: bool
    # 准备 retry_at，作为当前流程的中间状态或输出数据。
    retry_at: datetime | None = None
    # 调用 field 获取 details，供后续业务分支继续处理。
    details: Mapping[str, str | int | bool | Decimal | None] = field(default_factory=dict)

    # 业务意图：规范化 category/code/retry_at/details.
    def __post_init__(self) -> None:
        """规范化 category/code/retry_at/details."""
        # 失败分类允许边界传入枚举底层值，但最终必须归一为 QuotaErrorCategory。
        if not isinstance(self.category, QuotaErrorCategory):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "category", QuotaErrorCategory(self.category))
        # 调用 _code 完成当前阶段的外部交互或状态处理。
        _code(self.code, "quota failure code")
        # retry_at 有值时统一为 UTC；None 表示当前失败没有明确下一次重试时刻。
        if self.retry_at is not None:
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "retry_at", utc_datetime(self.retry_at, "retry_at"))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "details", _safe_values(self.details, field_name="failure details"))


# 业务意图：一次采集的完整结果（资源列表或 failure）.
@dataclass(frozen=True)
class QuotaObservationResult:
    """一次采集的完整结果（资源列表或 failure）.

    SUCCEEDED 至少需一个资源；FAILED/RATE_LIMITED/CREDENTIAL_INVALID 必须带 failure。
    """

    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 source_code，作为当前流程的中间状态或输出数据。
    source_code: str
    # 准备 source_version，作为当前流程的中间状态或输出数据。
    source_version: str
    # 准备 status，作为当前流程的中间状态或输出数据。
    status: QuotaObservationStatus
    # 准备 resources，作为当前流程的中间状态或输出数据。
    resources: tuple[QuotaWindowSnapshot, ...]
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 准备 completed_at，作为当前流程的中间状态或输出数据。
    completed_at: datetime
    # 准备 payload_hash，作为当前流程的中间状态或输出数据。
    payload_hash: str | None
    # 准备 failure，作为当前流程的中间状态或输出数据。
    failure: QuotaFailure | None = None
    # 调用 field 获取 metadata，供后续业务分支继续处理。
    metadata: Mapping[str, str | int | bool | Decimal | None] = field(default_factory=dict)

    # 业务意图：校验状态与 failure 搭配、资源去重与 payload_hash.
    def __post_init__(self) -> None:
        """校验状态与 failure 搭配、资源去重与 payload_hash."""
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.account_id, "account_id")
        # 调用 _code 完成当前阶段的外部交互或状态处理。
        _code(self.source_code, "source_code")
        # 调用 _code 完成当前阶段的外部交互或状态处理。
        _code(self.source_version, "source_version")
        # 外部值归一化为受控观察状态，后续 failure_required 判断据此执行。
        if not isinstance(self.status, QuotaObservationStatus):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "status", QuotaObservationStatus(self.status))
        # 调用 utc_datetime 获取 observed_at，供后续业务分支继续处理。
        observed_at = utc_datetime(self.observed_at, "observed_at")
        # 调用 utc_datetime 获取 completed_at，供后续业务分支继续处理。
        completed_at = utc_datetime(self.completed_at, "completed_at")
        # 完成时间不能早于观测时间，避免产生逆序生命周期记录。
        if completed_at < observed_at:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("completed_at must not precede observed_at")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "observed_at", observed_at)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "completed_at", completed_at)
        # 调用 tuple 获取 resources，供后续业务分支继续处理。
        resources = tuple(self.resources)
        # 同一次观测中资源键必须唯一，否则 resource_map 会静默覆盖先前快照。
        if len({resource.key for resource in resources}) != len(resources):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("quota observation contains duplicate resources")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "resources", resources)
        # 准备 failure_required，作为当前流程的中间状态或输出数据。
        failure_required = self.status in {
            QuotaObservationStatus.FAILED,
            QuotaObservationStatus.RATE_LIMITED,
            QuotaObservationStatus.CREDENTIAL_INVALID,
        }
        # 失败状态必须带 failure，成功/部分状态则不能凭空附带失败详情；两者不匹配即拒绝。
        if failure_required != (self.failure is not None):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("quota failure payload does not match observation status")
        # 根据 self.status is QuotaObservationStatus.SUCCEEDED and (not resources) 选择对应业务分支。
        if self.status is QuotaObservationStatus.SUCCEEDED and not resources:
            # SUCCEEDED 没有任何资源时无法证明采集成功，必须要求至少一个窗口/余额。
            raise ValueError("successful quota observation requires at least one resource")
        # payload_hash 若存在必须是小写 SHA-256，便于去重且不把原始响应内容带入结果。
        if self.payload_hash is not None and not re.fullmatch(r"[0-9a-f]{64}", self.payload_hash):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("payload_hash must be a lowercase SHA-256 digest")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "metadata", _safe_values(self.metadata, field_name="metadata"))

    # 业务意图：资源键到快照的只读映射.
    @property
    def resource_map(self) -> Mapping[QuotaResourceKey, QuotaWindowSnapshot]:
        """资源键到快照的只读映射."""
        # 按每个快照的稳定 key 建立只读索引，调用方不能通过映射修改结果对象集合。
        return MappingProxyType({resource.key: resource for resource in self.resources})


# 业务意图：主动采集请求：目标、请求时间、上次资源与原因.
@dataclass(frozen=True)
class QuotaFetchRequest:
    """主动采集请求：目标、请求时间、上次资源与原因."""

    # 准备 target，作为当前流程的中间状态或输出数据。
    target: AccountQuotaTarget
    # 准备 requested_at，作为当前流程的中间状态或输出数据。
    requested_at: datetime
    # 调用 field 获取 previous_resources，供后续业务分支继续处理。
    previous_resources: Mapping[QuotaResourceKey, QuotaWindowSnapshot] = field(default_factory=dict)
    # 准备 reason，作为当前流程的中间状态或输出数据。
    reason: QuotaFetchReason = QuotaFetchReason.SCHEDULED

    # 业务意图：校验 requested_at/reason 与 previous_resources 键一致性.
    def __post_init__(self) -> None:
        """校验 requested_at/reason 与 previous_resources 键一致性."""
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "requested_at", utc_datetime(self.requested_at, "requested_at"))
        # 允许 reason 以底层字符串传入，但最终统一成枚举以稳定分支语义。
        if not isinstance(self.reason, QuotaFetchReason):
            # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
            object.__setattr__(self, "reason", QuotaFetchReason(self.reason))
        # 调用 dict 获取 previous，供后续业务分支继续处理。
        previous = dict(self.previous_resources)
        # previous_resources 的字典键必须与快照自身 key 一一对应，防止读取错误资源作为基线。
        if any(key != snapshot.key for key, snapshot in previous.items()):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("previous resource mapping is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "previous_resources", MappingProxyType(previous))


# 业务意图：传输层请求；强制 follow_redirects=False.
@dataclass(frozen=True, repr=False)
class QuotaTransportRequest:
    """传输层请求；强制 follow_redirects=False."""

    # 准备 operation，作为当前流程的中间状态或输出数据。
    operation: str
    # 准备 method，作为当前流程的中间状态或输出数据。
    method: str
    # 准备 account_id，作为当前流程的中间状态或输出数据。
    account_id: int
    # 准备 external_account_id，作为当前流程的中间状态或输出数据。
    external_account_id: str
    # 准备 credential_handle，作为当前流程的中间状态或输出数据。
    credential_handle: QuotaCredentialHandle | None
    # 准备 timeout_ms，作为当前流程的中间状态或输出数据。
    timeout_ms: int
    # 准备 max_response_bytes，作为当前流程的中间状态或输出数据。
    max_response_bytes: int
    # 准备 url，作为当前流程的中间状态或输出数据。
    url: str
    # 调用 field 获取 header_templates，供后续业务分支继续处理。
    header_templates: Mapping[str, str] = field(default_factory=dict)
    # 准备 approved_ips，作为当前流程的中间状态或输出数据。
    approved_ips: tuple[str, ...] = ()
    # 准备 follow_redirects，作为当前流程的中间状态或输出数据。
    follow_redirects: bool = False

    # 业务意图：校验 method/URL/超时/响应体上限，并禁止重定向.
    def __post_init__(self) -> None:
        """校验 method/URL/超时/响应体上限，并禁止重定向."""
        # 调用 _code 完成当前阶段的外部交互或状态处理。
        _code(self.operation, "transport operation")
        # 传输契约只允许 GET/POST，避免来源配置借此执行未授权的其他 HTTP 方法。
        if self.method not in {"GET", "POST"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("transport method must be GET or POST")
        # 调用 _positive_int 完成当前阶段的外部交互或状态处理。
        _positive_int(self.account_id, "account_id")
        # URL 必须存在；更细的 scheme、host 和 SSRF 校验由 transport 层继续完成。
        if not isinstance(self.url, str) or not self.url:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("transport URL is required")
        # 调用 _bounded_int 完成当前阶段的外部交互或状态处理。
        _bounded_int(self.timeout_ms, "timeout_ms", minimum=100, maximum=30000)
        # 调用 _bounded_int 完成当前阶段的外部交互或状态处理。
        _bounded_int(self.max_response_bytes, "max_response_bytes", minimum=1, maximum=1048576)
        # 即使调用方显式传 True 也拒绝跟随重定向，防止认证头泄露到跳转目的地。
        if self.follow_redirects:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("quota transports must never follow redirects")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "header_templates", MappingProxyType(dict(self.header_templates)))


# 业务意图：传输层响应；headers 已小写化为只读映射.
@dataclass(frozen=True, repr=False)
class QuotaTransportResponse:
    """传输层响应；headers 已小写化为只读映射."""

    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code: int
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload: Mapping[str, Any] | None
    # 准备 headers，作为当前流程的中间状态或输出数据。
    headers: Mapping[str, str]
    # 准备 observed_at，作为当前流程的中间状态或输出数据。
    observed_at: datetime
    # 准备 body_size_bytes，作为当前流程的中间状态或输出数据。
    body_size_bytes: int

    # 业务意图：校验 status_code/payload 类型并小写化 headers.
    def __post_init__(self) -> None:
        """校验 status_code/payload 类型并小写化 headers."""
        # status_code 必须是标准 HTTP 范围内的整数，bool 不视为合法状态码。
        if (
            isinstance(self.status_code, bool)
            or not isinstance(self.status_code, int)
            or not 100 <= self.status_code <= 599
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("transport status_code is invalid")
        # payload 只接受映射或 None；原始文本响应不会在契约层被误当成 JSON 对象。
        if self.payload is not None and not isinstance(self.payload, Mapping):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("transport payload must be a mapping or None")
        # body_size_bytes 用于响应体上限审计，只允许非负整数。
        if (
            isinstance(self.body_size_bytes, bool)
            or not isinstance(self.body_size_bytes, int)
            or self.body_size_bytes < 0
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("body_size_bytes must be non-negative")
        # header 名和值转成字符串并统一小写键，便于下游按固定名称读取安全响应头。
        object.__setattr__(self, "headers", MappingProxyType({str(k).lower(): str(v) for k, v in self.headers.items()}))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "observed_at", utc_datetime(self.observed_at, "observed_at"))


# 业务意图：传输层安全错误基类（仅暴露 safe_code）.
class QuotaTransportError(RuntimeError):
    """传输层安全错误基类（仅暴露 safe_code）."""

    # 准备 safe_code，作为当前流程的中间状态或输出数据。
    safe_code = "quota_transport_failed"

    # 业务意图：以 safe_code 作为异常消息初始化.
    def __init__(self) -> None:
        """以 safe_code 作为异常消息初始化."""
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.safe_code)


# 业务意图：上游超时.
class QuotaTransportTimeoutError(QuotaTransportError):
    """上游超时."""

    # 准备 safe_code，作为当前流程的中间状态或输出数据。
    safe_code = "quota_transport_timeout"


# 业务意图：网络/协议层不可用.
class QuotaTransportUnavailableError(QuotaTransportError):
    """网络/协议层不可用."""

    # 准备 safe_code，作为当前流程的中间状态或输出数据。
    safe_code = "quota_transport_unavailable"


# 业务意图：安全策略拒绝（SSRF/私网/URL 非法等）.
class QuotaTransportSecurityError(QuotaTransportError):
    """安全策略拒绝（SSRF/私网/URL 非法等）."""

    # 准备 safe_code，作为当前流程的中间状态或输出数据。
    safe_code = "quota_transport_security_rejected"


# 业务意图：响应体超过允许上限.
class QuotaTransportResponseTooLargeError(QuotaTransportError):
    """响应体超过允许上限."""

    # 准备 safe_code，作为当前流程的中间状态或输出数据。
    safe_code = "quota_transport_response_too_large"


# 业务意图：额度来源运行时协议：执行一次 fetch.
class QuotaSourceRuntime(Protocol):
    """额度来源运行时协议：执行一次 fetch."""

    # 准备 source_code，作为当前流程的中间状态或输出数据。
    source_code: str
    # 准备 source_version，作为当前流程的中间状态或输出数据。
    source_version: str

    # 业务意图：执行一次采集并返回观测结果.
    async def fetch(self, request: QuotaFetchRequest) -> QuotaObservationResult:
        """执行一次采集并返回观测结果."""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：HTTP 传输协议.
class QuotaTransport(Protocol):
    """HTTP 传输协议."""

    # 业务意图：发送传输请求并返回响应.
    async def send(self, request: QuotaTransportRequest) -> QuotaTransportResponse:
        """发送传输请求并返回响应."""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "STANDARD_WINDOWS",
    "AccountQuotaTarget",
    "QuotaAcquisitionMode",
    "QuotaAuthScheme",
    "QuotaCredentialHandle",
    "QuotaDataQuality",
    "QuotaErrorCategory",
    "QuotaFailure",
    "QuotaFetchReason",
    "QuotaFetchRequest",
    "QuotaObservationResult",
    "QuotaObservationSource",
    "QuotaObservationStatus",
    "QuotaResourceKey",
    "QuotaResourceMode",
    "QuotaSourceRuntime",
    "QuotaTransport",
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
    "utc_datetime",
]
