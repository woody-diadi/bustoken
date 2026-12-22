"""
Contracts for canonical QUOTA-EQ valuation and immutable usage facts.

QUOTA-EQ 估值与不可变用量事实的领域契约。

定义全链路共用的快照、枚举、事实与仓储端口。
各数据类使用阶段：准入冻结（费率/范围/估值）→ 派发证据（原始 usage）→
归一化 → 入账事实 → outbox 投递。
"""

# 模块说明：实现 contracts 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping, Sequence 依赖，使 contracts 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 dataclass, field, replace 依赖，使 contracts 使用标准接口完成其职责
from dataclasses import dataclass, field, replace

# 装配 datetime, time 依赖，使 contracts 使用标准接口完成其职责
from datetime import datetime, time

# 装配 ROUND_HALF_UP, Decimal, InvalidOperation, localcontext 依赖，使 contracts 使用标准接口完成其职责
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

# 装配 Enum, StrEnum 依赖，使 contracts 使用标准接口完成其职责
from enum import Enum, StrEnum

# 装配 hashlib 依赖，使 contracts 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 contracts 使用标准接口完成其职责
import json

# 装配 re 依赖，使 contracts 使用标准接口完成其职责
import re

# 装配 MappingProxyType 依赖，使 contracts 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, Protocol 依赖，使 contracts 使用标准接口完成其职责
from typing import Any, Protocol

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_datetime as utc_datetime

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import nonnegative_int as validate_nonnegative_int

# 复用共享边界 app.utils.validation，避免在本模块复制其规则
from app.utils.validation import positive_int as positive_int


# 调用 Decimal 获取 AMOUNT_QUANTUM，供后续业务分支继续处理。
AMOUNT_QUANTUM = Decimal("0.000000000001")
# 准备 VALUATION_FORMULA_VERSION，作为当前流程的中间状态或输出数据。
VALUATION_FORMULA_VERSION = "quota-eq-v1"
# 准备 VALUATION_ROUNDING_MODE，作为当前流程的中间状态或输出数据。
VALUATION_ROUNDING_MODE = "ROUND_HALF_UP"
# 准备 ALIAS_NORMALIZATION_VERSION，作为当前流程的中间状态或输出数据。
ALIAS_NORMALIZATION_VERSION = "alias-v1"
# 准备 USAGE_NORMALIZATION_VERSION，作为当前流程的中间状态或输出数据。
USAGE_NORMALIZATION_VERSION = "usage-v1"
# 准备 TOKEN_DIMENSIONS，作为当前流程的中间状态或输出数据。
TOKEN_DIMENSIONS = (
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
    "reasoning_tokens",
)
# 准备 DIMENSION_UNITS，作为当前流程的中间状态或输出数据。
DIMENSION_UNITS = {
    "input_tokens": "token",
    "output_tokens": "token",
    "cache_read_tokens": "token",
    "cache_creation_tokens": "token",
    "reasoning_tokens": "token",
    "per_request": "request",
    "image": "image",
    "audio_second": "second",
    "credits": "credits",
}

# 调用 compile 获取 _SAFE_CODE_RE，供后续业务分支继续处理。
_SAFE_CODE_RE = re.compile(r"[a-z][a-z0-9_.:-]{0,127}")
# 调用 compile 获取 _REQUEST_ID_RE，供后续业务分支继续处理。
_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
# 调用 compile 获取 _HASH_RE，供后续业务分支继续处理。
_HASH_RE = re.compile(r"[0-9a-f]{64}")
# 调用 compile 获取 _SCOPE_KEY_RE，供后续业务分支继续处理。
_SCOPE_KEY_RE = re.compile(r"(?:system|enterprise:[1-9][0-9]*)")
# 调用 compile 获取 _WINDOW_TIME_RE，供后续业务分支继续处理。
_WINDOW_TIME_RE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,6})?)?")
# 调用 frozenset 获取 _SENSITIVE_KEYS，供后续业务分支继续处理。
_SENSITIVE_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "authorization",
        "client_secret",
        "cookie",
        "credential",
        "password",
        "private_key",
        "prompt",
        "refresh_token",
        "response",
        "secret",
        "token_value",
    }
)


# 业务意图：Preserve accounting's non-negative counter validation message.
def nonnegative_int(value: object, field_name: str) -> int:
    """Preserve accounting's non-negative counter validation message."""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return validate_nonnegative_int(value, field_name, label="non-negative")


# 业务意图：将值规范为 Decimal（拒绝 NaN/Inf）.
def decimal_value(
    value: Decimal | int | str,
    field_name: str,
    *,
    positive: bool = False,
    nonnegative: bool = False,
) -> Decimal:
    """将值规范为 Decimal（拒绝 NaN/Inf）."""
    # 账务金额禁止 binary float/bool，避免精度和类型隐式转换。
    if isinstance(value, (bool, float)):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must not use binary float")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 已是 Decimal 时保留对象，否则走 Decimal 的严格解析。
        result = value if isinstance(value, Decimal) else Decimal(value)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except (InvalidOperation, TypeError, ValueError):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a finite Decimal") from None
    # NaN/Infinity 不能进入后续比较或持久化。
    if not result.is_finite():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a finite Decimal")
    # 调用方按需要求严格正数或非负数，两个约束分别保留语义。
    if positive and result <= 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be positive")
    # 根据 nonnegative and result < 0 选择对应业务分支。
    if nonnegative and result < 0:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be non-negative")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：按会计精度量化金额（QUOTA-EQ）.
def quantize_amount(value: Decimal | int | str) -> Decimal:
    """按会计精度量化金额（QUOTA-EQ）."""
    # 调用 decimal_value 获取 amount，供后续业务分支继续处理。
    amount = decimal_value(value, "quota_eq_amount", nonnegative=True)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with localcontext() as context:
        # 局部提高精度并采用固定 HALF_UP，避免修改全局 Decimal 上下文。
        context.prec = 64
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return amount.quantize(AMOUNT_QUANTUM, rounding=ROUND_HALF_UP)


# 业务意图：解析峰谷窗口边界文本（HH:MM(:SS[.ffffff])）为 time。
def parse_window_time(value: object, field_name: str) -> time:
    """解析峰谷窗口边界文本（HH:MM(:SS[.ffffff])）为 time。"""
    # 先用正则限制格式，再交由标准库解析，拒绝模糊时间文本。
    if not isinstance(value, str) or not _WINDOW_TIME_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be HH:MM(:SS)")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return time.fromisoformat(value)


# 业务意图：校验安全短码字符串（原因码等）.
def safe_code(value: object, field_name: str) -> str:
    """校验安全短码字符串（原因码等）."""
    # code 只允许小写 ASCII 约定，保证 API、数据库和审计值可稳定比较。
    if not isinstance(value, str) or not _SAFE_CODE_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a canonical code")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：校验网关 request_id 格式。
def request_id(value: object, field_name: str = "request_id") -> str:
    """校验网关 request_id 格式。"""
    # request_id 允许大小写，但不允许空格和未约定标点。
    if not isinstance(value, str) or not _REQUEST_ID_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} is invalid")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：计算文本的 sha256 十六进制摘要。
def sha256_hex(value: object, field_name: str) -> str:
    """计算文本的 sha256 十六进制摘要。"""
    # 调用方传入的 digest 必须是小写 64 位 hex，避免混合格式导致幂等失效。
    if not isinstance(value, str) or not _HASH_RE.fullmatch(value):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a lowercase SHA-256 hex digest")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：将对象转换为可 JSON 化的规范值。
def _json_value(value: Any, *, path: str, depth: int = 0) -> Any:
    """将对象转换为可 JSON 化的规范值。"""
    # 限制嵌套深度，防止快照输入造成递归/资源消耗。
    if depth > 12:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{path} is too deeply nested")
    # 这些标量可直接进入 canonical JSON。
    if value is None or isinstance(value, (str, int, bool)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # binary float 会破坏跨语言的账务确定性。
    if isinstance(value, float):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{path} must not use binary float")
    # Decimal 统一序列化为定点字符串，保留精度且不产生科学计数法差异。
    if isinstance(value, Decimal):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return format(value, "f")
    # datetime 先校验时区，再以 UTC 固定格式落快照。
    if isinstance(value, datetime):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return utc_datetime(value, path).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    # Enum 快照使用其稳定 value 而非 Python 类名。
    if isinstance(value, Enum):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value.value
    # Mapping 递归校验 key、敏感字段和深度。
    if isinstance(value, Mapping):
        # 准备 result，作为当前流程的中间状态或输出数据。
        result: dict[str, Any] = {}
        # 遍历 value.items()，逐项执行当前集合的处理逻辑。
        for key, item in value.items():
            # JSON 对象键必须是字符串，不能把对象 repr 当作契约字段。
            if not isinstance(key, str):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{path} keys must be strings")
            # 快照禁止保存凭据、prompt/response 等敏感内容。
            if key.casefold() in _SENSITIVE_KEYS:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"{path} contains sensitive key {key!r}")
            # 调用 _json_value 获取 result[key]，供后续业务分支继续处理。
            result[key] = _json_value(item, path=f"{path}.{key}", depth=depth + 1)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result
    # 列表/元组递归处理；字符串和字节串在前面的标量分支结束。
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [_json_value(item, path=f"{path}[]", depth=depth + 1) for item in value]
    # 显式终止当前流程并向上层传递可识别的错误。
    raise ValueError(f"{path} contains unsupported value {type(value).__name__}")


# 业务意图：深拷贝并校验快照为 JSON 安全结构。
def safe_snapshot(value: Mapping[str, Any] | None, *, field_name: str) -> Mapping[str, Any]:
    """深拷贝并校验快照为 JSON 安全结构。"""
    # 调用 _json_value 获取 normalized，供后续业务分支继续处理。
    normalized = _json_value(value or {}, path=field_name)
    # 顶层快照必须保持 object 形状，不能把列表等值伪装成映射。
    if not isinstance(normalized, dict):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError(f"{field_name} must be a mapping")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return MappingProxyType(normalized)


# 业务意图：对结构做 canonical JSON 后 sha256，保证跨语言稳定哈希。
def canonical_digest(value: Mapping[str, Any]) -> str:
    """对结构做 canonical JSON 后 sha256，保证跨语言稳定哈希。"""
    # 先用同一安全规则规范化，再按排序 key/紧凑分隔符计算稳定摘要。
    normalized = _json_value(value, path="payload")
    # 调用 dumps 获取 payload，供后续业务分支继续处理。
    payload = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# 业务意图：会计域错误基类，携带 code。
class AccountingError(RuntimeError):
    """会计域错误基类，携带 code。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "accounting_error"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 409

    # 业务意图：保存错误码与可选 HTTP 状态。
    def __init__(self, code: str | None = None, *, status_code: int | None = None) -> None:
        """保存错误码与可选 HTTP 状态。"""
        # 子类默认值可被实例化时覆盖，供边界层映射具体业务错误。
        if code is not None:
            # 准备 self.code，作为当前流程的中间状态或输出数据。
            self.code = code
        # 根据 status_code is not None 选择对应业务分支。
        if status_code is not None:
            # 准备 self.status_code，作为当前流程的中间状态或输出数据。
            self.status_code = status_code
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(self.code)


# 业务意图：模型别名无法映射到规范模型。
class ModelMappingError(AccountingError):
    """模型别名无法映射到规范模型。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "collection_mapping_missing"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 400


# 业务意图：费率目录/档位不可用。
class RateCatalogError(AccountingError):
    """费率目录/档位不可用。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "quota_eq_rate_catalog_unavailable"
    # 准备 status_code，作为当前流程的中间状态或输出数据。
    status_code = 503


# 业务意图：费率目录缺少必要维度或溯源。
class IncompleteRateCatalogError(RateCatalogError):
    """费率目录缺少必要维度或溯源。"""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "quota_eq_rate_incomplete"


# 业务意图：用量事实幂等键冲突（payload 不一致）.
class FactConflictError(AccountingError):
    """用量事实幂等键冲突（payload 不一致）."""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "accounting_fact_conflict"


# 业务意图：违反事实不可变约束（重复冲正/替换等）.
class ImmutableFactError(AccountingError):
    """违反事实不可变约束（重复冲正/替换等）."""

    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "immutable_usage_fact"


# 业务意图：会计范围枚举（企业/部门/项目等）.
class AccountingScope(StrEnum):
    """会计范围枚举（企业/部门/项目等）."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 DEPARTMENT，作为当前流程的中间状态或输出数据。
    DEPARTMENT = "department"
    # 准备 PROJECT，作为当前流程的中间状态或输出数据。
    PROJECT = "project"


# 业务意图：网关请求生命周期状态枚举（契约层）.
class RequestStatus(StrEnum):
    """网关请求生命周期状态枚举（契约层）."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 WAITING_QUOTA_CYCLE，作为当前流程的中间状态或输出数据。
    WAITING_QUOTA_CYCLE = "waiting_quota_cycle"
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


# 业务意图：供应尝试状态枚举（契约层）.
class AttemptStatus(StrEnum):
    """供应尝试状态枚举（契约层）."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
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


# 业务意图：用量质量：exact/estimated 等。
class UsageQuality(StrEnum):
    """用量质量：exact/estimated 等。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 EXACT，作为当前流程的中间状态或输出数据。
    EXACT = "exact"
    # 准备 ESTIMATED，作为当前流程的中间状态或输出数据。
    ESTIMATED = "estimated"


# 业务意图：Stable machine reasons for gateway/reservation termination.
class AccountingTerminationReason(StrEnum):
    """Stable machine reasons for gateway/reservation termination."""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__

    # 准备 STREAM_USAGE_MISSING，作为当前流程的中间状态或输出数据。
    STREAM_USAGE_MISSING = "stream_usage_missing"
    # 准备 CLIENT_CANCELLED，作为当前流程的中间状态或输出数据。
    CLIENT_CANCELLED = "client_cancelled"
    # 准备 STREAM_TRANSPORT_FAILED，作为当前流程的中间状态或输出数据。
    STREAM_TRANSPORT_FAILED = "stream_transport_failed"
    # 准备 GATEWAY_NO_USAGE，作为当前流程的中间状态或输出数据。
    GATEWAY_NO_USAGE = "gateway_no_usage"


# 业务意图：证据模式：上游原生/混合/人工等。
class EvidenceMode(StrEnum):
    """证据模式：上游原生/混合/人工等。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 RESPONSE_USAGE，作为当前流程的中间状态或输出数据。
    RESPONSE_USAGE = "response_usage"
    # 准备 VENDOR_STATEMENT，作为当前流程的中间状态或输出数据。
    VENDOR_STATEMENT = "vendor_statement"
    # 准备 BALANCE_DELTA，作为当前流程的中间状态或输出数据。
    BALANCE_DELTA = "balance_delta"
    # 准备 HYBRID，作为当前流程的中间状态或输出数据。
    HYBRID = "hybrid"


# 业务意图：会计事实类型：USAGE/REVERSAL/REPLACEMENT。
class AccountingKind(StrEnum):
    """会计事实类型：USAGE/REVERSAL/REPLACEMENT。"""

    # 保留迁移前字符串枚举的名称表示，避免日志与调用方输出改变。
    __str__ = Enum.__str__
    # 保存 __format__ 的阶段状态，供 contracts 后续判断与输出复用
    __format__ = Enum.__format__
    # 准备 USAGE，作为当前流程的中间状态或输出数据。
    USAGE = "usage"
    # 准备 REVERSAL，作为当前流程的中间状态或输出数据。
    REVERSAL = "reversal"
    # 准备 REPLACEMENT，作为当前流程的中间状态或输出数据。
    REPLACEMENT = "replacement"


# 业务意图：范围快照：入账与准入阶段冻结的企业/部门/项目归属。
@dataclass(frozen=True)
class ScopeSnapshot:
    """范围快照：入账与准入阶段冻结的企业/部门/项目归属。"""

    # 准备 accounting_scope，作为当前流程的中间状态或输出数据。
    accounting_scope: AccountingScope
    # 准备 user_id，作为当前流程的中间状态或输出数据。
    user_id: int
    # 准备 user_primary_department_id，作为当前流程的中间状态或输出数据。
    user_primary_department_id: int
    # 准备 access_key_id，作为当前流程的中间状态或输出数据。
    access_key_id: int
    # 准备 department_id，作为当前流程的中间状态或输出数据。
    department_id: int | None = None
    # 准备 project_id，作为当前流程的中间状态或输出数据。
    project_id: int | None = None
    # 准备 project_department_allocation_id，作为当前流程的中间状态或输出数据。
    project_department_allocation_id: int | None = None
    # 调用 field 获取 attributes，供后续业务分支继续处理。
    attributes: Mapping[str, Any] = field(default_factory=dict)

    # 业务意图：校验范围字段合法性。
    def __post_init__(self) -> None:
        """校验范围字段合法性。"""
        # accounting_scope 决定 department/project 字段的互斥形状。
        if not isinstance(self.accounting_scope, AccountingScope):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("accounting_scope is invalid")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.user_id, "user_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.user_primary_department_id, "user_primary_department_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.access_key_id, "access_key_id")
        # 根据 self.accounting_scope is AccountingScope.DEPARTMENT 选择对应业务分支。
        if self.accounting_scope is AccountingScope.DEPARTMENT:
            # department scope 必须有部门，且不能混入 project 归属。
            positive_int(self.department_id, "department_id")
            # 根据 self.project_id is not None or self.project_department_allocation_id is not None 选择对应业务分支。
            if self.project_id is not None or self.project_department_allocation_id is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("department scope cannot contain project fields")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # project scope 同时需要 project 与 allocation，且不接受 department_id。
            positive_int(self.project_id, "project_id")
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.project_department_allocation_id, "project_department_allocation_id")
            # 根据 self.department_id is not None 选择对应业务分支。
            if self.department_id is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("project scope cannot contain department_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "attributes", safe_snapshot(self.attributes, field_name="scope.attributes"))

    # 业务意图：序列化为可持久化 JSON。
    def to_json(self) -> dict[str, Any]:
        """序列化为可持久化 JSON。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "accounting_scope": self.accounting_scope.value,
            "user_id": self.user_id,
            "user_primary_department_id": self.user_primary_department_id,
            "access_key_id": self.access_key_id,
            "department_id": self.department_id,
            "project_id": self.project_id,
            "project_department_allocation_id": self.project_department_allocation_id,
            "attributes": dict(self.attributes),
        }


# 业务意图：额度扣减目标：指向具体配额账户维度。
@dataclass(frozen=True)
class QuotaTarget:
    """额度扣减目标：指向具体配额账户维度。"""

    # 准备 quota_account_id，作为当前流程的中间状态或输出数据。
    quota_account_id: int
    # 准备 estimated_quota_eq，作为当前流程的中间状态或输出数据。
    estimated_quota_eq: Decimal
    # 准备 authorized_quota_eq，作为当前流程的中间状态或输出数据。
    authorized_quota_eq: Decimal
    # 准备 retry_policy_version，作为当前流程的中间状态或输出数据。
    retry_policy_version: str
    # 准备 max_billable_attempts，作为当前流程的中间状态或输出数据。
    max_billable_attempts: int
    # 准备 quota_reservation_id，作为当前流程的中间状态或输出数据。
    quota_reservation_id: int | None = None
    # 调用 field 获取 estimate_snapshot，供后续业务分支继续处理。
    estimate_snapshot: Mapping[str, Any] = field(default_factory=dict)

    # 业务意图：校验额度目标字段。
    def __post_init__(self) -> None:
        """校验额度目标字段。"""
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.quota_account_id, "quota_account_id")
        # 调用 quantize_amount 获取 estimated，供后续业务分支继续处理。
        estimated = quantize_amount(self.estimated_quota_eq)
        # 调用 quantize_amount 获取 authorized，供后续业务分支继续处理。
        authorized = quantize_amount(self.authorized_quota_eq)
        # authorized 是预冻结上界，不能低于 admission 的 estimated 金额。
        if authorized < estimated:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("authorized_quota_eq cannot be below estimated_quota_eq")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.retry_policy_version, "retry_policy_version")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.max_billable_attempts, "max_billable_attempts")
        # reservation id 在已经落库的请求上必须是正整数，准入初始值允许为空。
        if self.quota_reservation_id is not None:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.quota_reservation_id, "quota_reservation_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "estimated_quota_eq", estimated)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "authorized_quota_eq", authorized)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "estimate_snapshot",
            safe_snapshot(self.estimate_snapshot, field_name="quota_target.estimate_snapshot"),
        )


# 业务意图：规范模型身份（id/code/family）；费率与入账共用。
@dataclass(frozen=True)
class ModelCollectionIdentity:
    """规范模型身份（id/code/family）；费率与入账共用。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 code，作为当前流程的中间状态或输出数据。
    code: str
    # 准备 model_family，作为当前流程的中间状态或输出数据。
    model_family: str

    # 业务意图：校验规范模型身份。
    def __post_init__(self) -> None:
        """校验规范模型身份。"""
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.id, "collection_id")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.code, "collection_code")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.model_family, "model_family")

    # 业务意图：序列化规范模型身份。
    def to_json(self) -> dict[str, Any]:
        """序列化规范模型身份。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"id": self.id, "code": self.code, "model_family": self.model_family}


# 业务意图：用户别名身份：原始别名到规范模型的映射结果。
@dataclass(frozen=True)
class CollectionAliasIdentity:
    """用户别名身份：原始别名到规范模型的映射结果。"""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 alias，作为当前流程的中间状态或输出数据。
    alias: str
    # 准备 normalized_alias，作为当前流程的中间状态或输出数据。
    normalized_alias: str
    # 准备 client_type，作为当前流程的中间状态或输出数据。
    client_type: str | None
    # 准备 normalization_version，作为当前流程的中间状态或输出数据。
    normalization_version: str
    # 准备 collection，作为当前流程的中间状态或输出数据。
    collection: ModelCollectionIdentity

    # 业务意图：校验别名身份字段。
    def __post_init__(self) -> None:
        """校验别名身份字段。"""
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.id, "collection_alias_id")
        # 原始和规范别名都不能为空，避免产生不可追溯的模型映射。
        if not self.alias or not self.normalized_alias:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("model alias is invalid")
        # client_type 缺失表示通用别名；存在时必须是安全短码。
        if self.client_type is not None:
            # 调用 safe_code 完成当前阶段的外部交互或状态处理。
            safe_code(self.client_type, "client_type")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.normalization_version, "alias_normalization_version")

    # 业务意图：序列化别名身份。
    def to_json(self) -> dict[str, Any]:
        """序列化别名身份。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "alias": self.alias,
            "normalized_alias": self.normalized_alias,
            "client_type": self.client_type,
            "normalization_version": self.normalization_version,
            "collection": self.collection.to_json(),
        }


# 业务意图：完整模型身份快照：请求别名、服务模型与估值模型。
@dataclass(frozen=True)
class ModelIdentitySnapshot:
    """完整模型身份快照：请求别名、服务模型与估值模型。"""

    # 准备 requested_model_raw，作为当前流程的中间状态或输出数据。
    requested_model_raw: str
    # 准备 collection_alias，作为当前流程的中间状态或输出数据。
    collection_alias: CollectionAliasIdentity
    # 准备 served_collection，作为当前流程的中间状态或输出数据。
    served_collection: ModelCollectionIdentity
    # 准备 valuation_model，作为当前流程的中间状态或输出数据。
    valuation_model: ModelCollectionIdentity

    # 业务意图：校验模型身份一致性。
    def __post_init__(self) -> None:
        """校验模型身份一致性。"""
        # 原始模型名用于审计，不能为空或无限增长。
        if not self.requested_model_raw or len(self.requested_model_raw) > 255:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("requested_model_raw is invalid")
        # 估值模型必须等于请求别名解析出的 canonical model，服务模型可独立记录。
        if self.valuation_model.id != self.collection_alias.collection.id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("valuation model must equal requested canonical model")

    # 业务意图：返回请求侧对应的规范模型。
    @property
    def requested_collection(self) -> ModelCollectionIdentity:
        """返回请求侧对应的规范模型。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.collection_alias.collection

    # 业务意图：序列化模型身份快照。
    def to_json(self) -> dict[str, Any]:
        """序列化模型身份快照。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "requested_model_raw": self.requested_model_raw,
            "collection_alias": self.collection_alias.to_json(),
            "requested_collection": self.requested_collection.to_json(),
            "served_collection": self.served_collection.to_json(),
            "valuation_model": self.valuation_model.to_json(),
        }


# 业务意图：计费维度快照（名称/单位）；对应费率档案维度。


# 业务意图：计费档案快照：归一化合约版本与维度集合（准入冻结）.


# 业务意图：归一化后的互斥计费量；入账与估值计算输入。
@dataclass(frozen=True)
class NormalizedQuantitySnapshot:
    """归一化后的互斥计费量；入账与估值计算输入。"""

    # 准备 input_tokens，作为当前流程的中间状态或输出数据。
    input_tokens: int
    # 准备 output_tokens，作为当前流程的中间状态或输出数据。
    output_tokens: int
    # 准备 cache_read_tokens，作为当前流程的中间状态或输出数据。
    cache_read_tokens: int = 0
    # 准备 cache_creation_tokens，作为当前流程的中间状态或输出数据。
    cache_creation_tokens: int = 0
    # 准备 reasoning_tokens，作为当前流程的中间状态或输出数据。
    reasoning_tokens: int = 0
    # 准备 per_request，作为当前流程的中间状态或输出数据。
    per_request: int = 1
    # 调用 field 获取 additional_quantities，供后续业务分支继续处理。
    additional_quantities: Mapping[str, Decimal] = field(default_factory=dict)

    # 业务意图：校验各 token 量非负并处理附加量。
    def __post_init__(self) -> None:
        """校验各 token 量非负并处理附加量。"""
        # token 主维度和 request 次数统一限制为非负整数。
        for field_name in (*TOKEN_DIMENSIONS, "per_request"):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, field_name)
            # 当前分支保留字段名语义，便于以后对 per_request 增加独立规则。
            if field_name == "per_request":
                # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
                nonnegative_int(value, field_name)
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
                nonnegative_int(value, field_name)
        # 准备 additional，作为当前流程的中间状态或输出数据。
        additional: dict[str, Decimal] = {}
        # 附加量只能使用非 token 白名单维度，且统一保存为非负 Decimal。
        for name, value in self.additional_quantities.items():
            # 根据 name in TOKEN_DIMENSIONS or name == 'per_request' or name not in DIMENSION_UNITS 选择对应业务分支。
            if name in TOKEN_DIMENSIONS or name == "per_request" or name not in DIMENSION_UNITS:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError(f"invalid additional quantity {name}")
            # 调用 decimal_value 获取 additional[name]，供后续业务分支继续处理。
            additional[name] = decimal_value(value, name, nonnegative=True)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "additional_quantities", MappingProxyType(additional))

    # 业务意图：汇总主要 token 量。
    @property
    def total_tokens(self) -> int:
        """汇总主要 token 量。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return sum(getattr(self, name) for name in TOKEN_DIMENSIONS)

    # 业务意图：返回维度→数量映射。
    def quantities(self) -> Mapping[str, Decimal]:
        """返回维度→数量映射。"""
        # 准备 values，作为当前流程的中间状态或输出数据。
        values = {name: Decimal(getattr(self, name)) for name in TOKEN_DIMENSIONS}
        # 调用 Decimal 获取 values['per_request']，供后续业务分支继续处理。
        values["per_request"] = Decimal(self.per_request)
        # 调用 update 完成当前阶段的外部交互或状态处理。
        values.update(self.additional_quantities)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return MappingProxyType(values)

    # 业务意图：序列化归一化量。
    def to_json(self) -> dict[str, Any]:
        """序列化归一化量。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            **{name: getattr(self, name) for name in TOKEN_DIMENSIONS},
            "total_tokens": self.total_tokens,
            "per_request": self.per_request,
            "additional_quantities": {name: format(value, "f") for name, value in self.additional_quantities.items()},
        }

    # 业务意图：从 JSON 恢复归一化量。
    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> NormalizedQuantitySnapshot:
        """从 JSON 恢复归一化量。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            **{name: int(value.get(name, 0)) for name in TOKEN_DIMENSIONS},
            per_request=int(value.get("per_request", 1)),
            additional_quantities={
                name: Decimal(str(item)) for name, item in dict(value.get("additional_quantities") or {}).items()
            },
        )


# 业务意图：上游原始 usage 快照；协议字段映射后的原始层（结算前证据）.
@dataclass(frozen=True)
class RawUsageSnapshot:
    """上游原始 usage 快照；协议字段映射后的原始层（结算前证据）."""

    # 准备 protocol，作为当前流程的中间状态或输出数据。
    protocol: str
    # 准备 raw_input_tokens，作为当前流程的中间状态或输出数据。
    raw_input_tokens: int
    # 准备 raw_output_tokens，作为当前流程的中间状态或输出数据。
    raw_output_tokens: int
    # 准备 raw_cache_read_tokens，作为当前流程的中间状态或输出数据。
    raw_cache_read_tokens: int = 0
    # 准备 raw_cache_creation_tokens，作为当前流程的中间状态或输出数据。
    raw_cache_creation_tokens: int = 0
    # 准备 raw_reasoning_tokens，作为当前流程的中间状态或输出数据。
    raw_reasoning_tokens: int = 0
    # 准备 raw_total_tokens，作为当前流程的中间状态或输出数据。
    raw_total_tokens: int | None = None
    # 准备 parse_version，作为当前流程的中间状态或输出数据。
    parse_version: str = "raw-usage-v1"
    # 准备 evidence_version，作为当前流程的中间状态或输出数据。
    evidence_version: str = "1"
    # 准备 upstream_request_id，作为当前流程的中间状态或输出数据。
    upstream_request_id: str | None = None
    # 准备 upstream_reported_model，作为当前流程的中间状态或输出数据。
    upstream_reported_model: str | None = None
    # 准备 response_status，作为当前流程的中间状态或输出数据。
    response_status: int | None = None
    # 调用 field 获取 provider_usage，供后续业务分支继续处理。
    provider_usage: Mapping[str, Any] = field(default_factory=dict)
    # 调用 field 获取 semantics，供后续业务分支继续处理。
    semantics: Mapping[str, Any] = field(default_factory=dict)

    # 业务意图：校验原始 token 字段与协议元数据。
    def __post_init__(self) -> None:
        """校验原始 token 字段与协议元数据。"""
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.protocol, "protocol")
        # 原始 token 维度保留 provider 报告值，但不能为负数。
        for field_name in (
            "raw_input_tokens",
            "raw_output_tokens",
            "raw_cache_read_tokens",
            "raw_cache_creation_tokens",
            "raw_reasoning_tokens",
        ):
            # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
            nonnegative_int(getattr(self, field_name), field_name)
        # total_tokens 可缺失；存在时同样必须是非负整数。
        if self.raw_total_tokens is not None:
            # 调用 nonnegative_int 完成当前阶段的外部交互或状态处理。
            nonnegative_int(self.raw_total_tokens, "raw_total_tokens")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.parse_version, "parse_version")
        # evidence_version 是审计标识，不能为空。
        if not isinstance(self.evidence_version, str) or not self.evidence_version:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("evidence_version is invalid")
        # provider id/model 是可选元数据，但长度受数据库字段边界约束。
        if self.upstream_request_id is not None and len(self.upstream_request_id) > 255:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("upstream_request_id is invalid")
        # 根据 self.upstream_reported_model is not None and len(self.upstream_reported_model) >… 选择对应业务分支。
        if self.upstream_reported_model is not None and len(self.upstream_reported_model) > 255:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("upstream_reported_model is invalid")
        # HTTP 状态存在时必须落在标准 100-599 区间。
        if self.response_status is not None and not 100 <= self.response_status <= 599:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("response_status is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "provider_usage",
            safe_snapshot(self.provider_usage, field_name="provider_usage"),
        )
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "semantics", safe_snapshot(self.semantics, field_name="usage_semantics"))

    # 业务意图：序列化原始用量。
    def to_json(self) -> dict[str, Any]:
        """序列化原始用量。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "protocol": self.protocol,
            "raw_input_tokens": self.raw_input_tokens,
            "raw_output_tokens": self.raw_output_tokens,
            "raw_cache_read_tokens": self.raw_cache_read_tokens,
            "raw_cache_creation_tokens": self.raw_cache_creation_tokens,
            "raw_reasoning_tokens": self.raw_reasoning_tokens,
            "raw_total_tokens": self.raw_total_tokens,
            "parse_version": self.parse_version,
            "evidence_version": self.evidence_version,
            "upstream_request_id": self.upstream_request_id,
            "upstream_reported_model": self.upstream_reported_model,
            "response_status": self.response_status,
            "provider_usage": dict(self.provider_usage),
            "semantics": dict(self.semantics),
        }

    # 业务意图：从 JSON 恢复原始用量。
    @classmethod
    def from_json(cls, value: Mapping[str, Any]) -> RawUsageSnapshot:
        """从 JSON 恢复原始用量。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(
            protocol=str(value["protocol"]),
            raw_input_tokens=int(value.get("raw_input_tokens", 0)),
            raw_output_tokens=int(value.get("raw_output_tokens", 0)),
            raw_cache_read_tokens=int(value.get("raw_cache_read_tokens", 0)),
            raw_cache_creation_tokens=int(value.get("raw_cache_creation_tokens", 0)),
            raw_reasoning_tokens=int(value.get("raw_reasoning_tokens", 0)),
            raw_total_tokens=(int(value["raw_total_tokens"]) if value.get("raw_total_tokens") is not None else None),
            parse_version=str(value.get("parse_version", "raw-usage-v1")),
            evidence_version=str(value.get("evidence_version", "1")),
            upstream_request_id=value.get("upstream_request_id"),
            upstream_reported_model=value.get("upstream_reported_model"),
            response_status=(int(value["response_status"]) if value.get("response_status") else None),
            provider_usage=dict(value.get("provider_usage") or {}),
            semantics=dict(value.get("semantics") or {}),
        )


# 业务意图：原始用量 + 归一化量 + 合约版本；连接提取与计费。
@dataclass(frozen=True)
class UsageNormalizationResult:
    """原始用量 + 归一化量 + 合约版本；连接提取与计费。"""

    # 准备 raw_usage，作为当前流程的中间状态或输出数据。
    raw_usage: RawUsageSnapshot
    # 准备 normalized_quantities，作为当前流程的中间状态或输出数据。
    normalized_quantities: NormalizedQuantitySnapshot
    # 准备 usage_normalization_version，作为当前流程的中间状态或输出数据。
    usage_normalization_version: str = USAGE_NORMALIZATION_VERSION

    # 业务意图：校验归一化结果内嵌对象。
    def __post_init__(self) -> None:
        """校验归一化结果内嵌对象。"""
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.usage_normalization_version, "usage_normalization_version")

    # 业务意图：序列化归一化结果。
    def to_json(self) -> dict[str, Any]:
        """序列化归一化结果。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "raw_usage_snapshot": self.raw_usage.to_json(),
            "normalized_quantity_snapshot": self.normalized_quantities.to_json(),
            "usage_normalization_version": self.usage_normalization_version,
        }


# 业务意图：单维度费率行快照（含原币与固定折算溯源），保存 QUOTA-EQ 单价。


# 业务意图：峰谷时间系数快照：准入命中的窗口与折扣系数，随费率快照冻结。


# 业务意图：完整 QUOTA-EQ 费率快照：档案+费率行+估值模型；准入冻结、入账只读。


# 业务意图：估值结果快照：费率 + 数量 + 金额。


# 业务意图：准入估值：预估数量与冻结费率，用于额度预冻结。


# 业务意图：用量事实上下文：企业/请求/attempt/范围/模型等关联键。
@dataclass(frozen=True)
class UsageFactContext:
    """用量事实上下文：企业/请求/attempt/范围/模型等关联键。"""

    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 request_id，作为当前流程的中间状态或输出数据。
    request_id: str
    # 准备 provider_attempt_id，作为当前流程的中间状态或输出数据。
    provider_attempt_id: int
    # 准备 quota_reservation_id，作为当前流程的中间状态或输出数据。
    quota_reservation_id: int
    # 准备 scope，作为当前流程的中间状态或输出数据。
    scope: ScopeSnapshot
    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 provider_scope_key，作为当前流程的中间状态或输出数据。
    provider_scope_key: str
    # 准备 provider_account_id，作为当前流程的中间状态或输出数据。
    provider_account_id: int
    # 准备 account_scope_key，作为当前流程的中间状态或输出数据。
    account_scope_key: str
    # 准备 client_type，作为当前流程的中间状态或输出数据。
    client_type: str
    # 准备 routing_snapshot，作为当前流程的中间状态或输出数据。
    routing_snapshot: Mapping[str, Any]
    # 准备 model_identity，作为当前流程的中间状态或输出数据。
    model_identity: ModelIdentitySnapshot
    # 准备 normalized_service_tier，作为当前流程的中间状态或输出数据。
    normalized_service_tier: str
    # 准备 quota_eq_rate_catalog_id，作为当前流程的中间状态或输出数据。
    quota_eq_rate_catalog_id: int | None
    # 准备 stream，作为当前流程的中间状态或输出数据。
    stream: bool
    # 准备 cost_version_id_at_dispatch，作为当前流程的中间状态或输出数据。
    cost_version_id_at_dispatch: int | None = None

    # 业务意图：校验上下文必填字段。
    def __post_init__(self) -> None:
        """校验上下文必填字段。"""
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.enterprise_id, "enterprise_id")
        # 调用 request_id 完成当前阶段的外部交互或状态处理。
        request_id(self.request_id)
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.provider_attempt_id, "provider_attempt_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.quota_reservation_id, "quota_reservation_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.provider_id, "provider_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.provider_account_id, "provider_account_id")
        # provider/account scope key 都必须是 system 或 enterprise:<id>。
        if not _SCOPE_KEY_RE.fullmatch(self.provider_scope_key):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("provider_scope_key is invalid")
        # 根据 not _SCOPE_KEY_RE.fullmatch(self.account_scope_key) 选择对应业务分支。
        if not _SCOPE_KEY_RE.fullmatch(self.account_scope_key):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("account_scope_key is invalid")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.client_type, "client_type")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.normalized_service_tier, "normalized_service_tier")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        # catalog id 和 cost version 是可选关联，但存在时必须指向正 ID。
        if self.quota_eq_rate_catalog_id is not None:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.quota_eq_rate_catalog_id, "quota_eq_rate_catalog_id")
        # stream 是协议形状的一部分，不能用 truthy 值替代布尔值。
        if not isinstance(self.stream, bool):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("stream must be a boolean")
        # 根据 self.cost_version_id_at_dispatch is not None 选择对应业务分支。
        if self.cost_version_id_at_dispatch is not None:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.cost_version_id_at_dispatch, "cost_version_id_at_dispatch")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "routing_snapshot",
            safe_snapshot(self.routing_snapshot, field_name="routing_snapshot"),
        )

    # 业务意图：序列化事实上下文。
    def to_json(self) -> dict[str, Any]:
        """序列化事实上下文。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "enterprise_id": self.enterprise_id,
            "request_id": self.request_id,
            "provider_attempt_id": self.provider_attempt_id,
            "quota_reservation_id": self.quota_reservation_id,
            "scope": self.scope.to_json(),
            "provider_id": self.provider_id,
            "provider_scope_key": self.provider_scope_key,
            "provider_account_id": self.provider_account_id,
            "account_scope_key": self.account_scope_key,
            "client_type": self.client_type,
            "routing_snapshot": dict(self.routing_snapshot),
            "model_identity": self.model_identity.to_json(),
            "normalized_service_tier": self.normalized_service_tier,
            "quota_eq_rate_catalog_id": self.quota_eq_rate_catalog_id,
            "stream": self.stream,
            "cost_version_id_at_dispatch": self.cost_version_id_at_dispatch,
        }


# 业务意图：不可变用量会计事实：金额、质量、证据与载荷哈希。
@dataclass(frozen=True)
class UsageFact:
    """不可变用量会计事实：金额、质量、证据与载荷哈希。"""

    # 准备 context，作为当前流程的中间状态或输出数据。
    context: UsageFactContext
    # 准备 accounting_kind，作为当前流程的中间状态或输出数据。
    accounting_kind: AccountingKind
    # 准备 fact_key，作为当前流程的中间状态或输出数据。
    fact_key: str
    # 准备 fact_payload_hash，作为当前流程的中间状态或输出数据。
    fact_payload_hash: str
    # 准备 raw_usage，作为当前流程的中间状态或输出数据。
    raw_usage: RawUsageSnapshot
    # 准备 normalized_quantities，作为当前流程的中间状态或输出数据。
    normalized_quantities: NormalizedQuantitySnapshot
    # 准备 usage_normalization_version，作为当前流程的中间状态或输出数据。
    usage_normalization_version: str
    # 事实必须携带完整准入计费证据，作为历史重算与审计的唯一价格依据。
    governance_pricing_snapshot: Mapping[str, Any]
    # 准备 quota_eq_amount，作为当前流程的中间状态或输出数据。
    quota_eq_amount: Decimal
    # 准备 usage_quality，作为当前流程的中间状态或输出数据。
    usage_quality: UsageQuality
    # 准备 evidence_mode，作为当前流程的中间状态或输出数据。
    evidence_mode: EvidenceMode
    # 准备 evidence_snapshot，作为当前流程的中间状态或输出数据。
    evidence_snapshot: Mapping[str, Any]
    # 准备 accounted_at，作为当前流程的中间状态或输出数据。
    accounted_at: datetime
    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int | None = None
    # 准备 reversal_of_id，作为当前流程的中间状态或输出数据。
    reversal_of_id: int | None = None
    # 准备 replacement_of_id，作为当前流程的中间状态或输出数据。
    replacement_of_id: int | None = None
    # 准备 correction_group_key，作为当前流程的中间状态或输出数据。
    correction_group_key: str | None = None

    # 业务意图：校验事实完整性并规范化金额。
    def __post_init__(self) -> None:
        """校验事实完整性并规范化金额。"""
        # 已持久化 id 可选；一旦存在必须是正整数。
        if self.id is not None:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.id, "usage_record_id")
        # 根据 not isinstance(self.accounting_kind, AccountingKind) 选择对应业务分支。
        if not isinstance(self.accounting_kind, AccountingKind):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("accounting_kind is invalid")
        # 根据 not isinstance(self.usage_quality, UsageQuality) 选择对应业务分支。
        if not isinstance(self.usage_quality, UsageQuality):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("usage_quality is invalid")
        # 根据 not isinstance(self.evidence_mode, EvidenceMode) 选择对应业务分支。
        if not isinstance(self.evidence_mode, EvidenceMode):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("evidence_mode is invalid")
        # 根据 not isinstance(self.fact_key, str) or not self.fact_key or len(self.fact_key) > 1… 选择对应业务分支。
        if not isinstance(self.fact_key, str) or not self.fact_key or len(self.fact_key) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("fact_key is invalid")
        # 调用 sha256_hex 完成当前阶段的外部交互或状态处理。
        sha256_hex(self.fact_payload_hash, "fact_payload_hash")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.usage_normalization_version, "usage_normalization_version")
        # 调用 quantize_amount 获取 amount，供后续业务分支继续处理。
        amount = quantize_amount(self.quota_eq_amount)
        # The only monetary evidence is the complete admission-frozen route contract.
        if not self.governance_pricing_snapshot:
            # 终止 __post_init__ 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("usage fact requires admission pricing")
        # 经 dict 取得 frozen，供 __post_init__ 后续步骤使用
        frozen = dict(self.governance_pricing_snapshot or {})
        # 调用 dict 获取 attempt_pricing，供后续业务分支继续处理。
        attempt_pricing = dict(frozen.get("attempt_pricing") or {})
        # 调用 dict 获取 rule，供后续业务分支继续处理。
        rule = dict(attempt_pricing.get("pricing_rule") or {})
        # 调用 dict 获取 route，供后续业务分支继续处理。
        route = dict(attempt_pricing.get("route") or {})
        # 调用 dict 获取 actual，供后续业务分支继续处理。
        actual = dict(frozen.get("actual_valuation") or {})
        # 调用 dict 获取 actual_rule，供后续业务分支继续处理。
        actual_rule = dict(actual.get("pricing_rule") or {})
        # 规则身份、租户、计价模型/画像和最终额度必须相互一致，防止拼接合法片段伪造事实。
        if (
            int(rule.get("enterprise_id", 0)) != self.context.enterprise_id
            or int(rule.get("id", 0)) != int(actual_rule.get("id", 0))
            or str(rule.get("checksum") or "") != str(actual_rule.get("checksum") or "")
            or int(route.get("collection_id", 0)) != self.context.model_identity.valuation_model.id
            or Decimal(str(actual.get("quota_eq_amount", "-1"))) != amount
        ):
            # 任一治理快照字段不一致都表示事实不可重现。
            raise ValueError("usage fact governance pricing snapshot is not reproducible")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "governance_pricing_snapshot",
            safe_snapshot(
                frozen,
                field_name="governance_pricing_snapshot",
            ),
        )
        # USAGE 不能引用其他事实；REVERSAL/REPLACEMENT 各自只允许一个目标关系。
        if self.accounting_kind is AccountingKind.USAGE:
            # 根据 self.reversal_of_id is not None or self.replacement_of_id is not None 选择对应业务分支。
            if self.reversal_of_id is not None or self.replacement_of_id is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("usage fact cannot reference another fact")
        # 根据 self.accounting_kind is AccountingKind.REVERSAL 选择对应业务分支。
        elif self.accounting_kind is AccountingKind.REVERSAL:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.reversal_of_id, "reversal_of_id")
            # 根据 self.replacement_of_id is not None 选择对应业务分支。
            if self.replacement_of_id is not None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("reversal cannot have replacement_of_id")
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.replacement_of_id, "replacement_of_id")
            # 根据 self.reversal_of_id is not None or not self.correction_group_key 选择对应业务分支。
            if self.reversal_of_id is not None or not self.correction_group_key:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("replacement requires one target and correction group")
        # correction_group_key 可缺失，但存在时受数据库长度约束。
        if self.correction_group_key is not None and len(self.correction_group_key) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("correction_group_key is invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "quota_eq_amount", amount)
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "accounted_at", utc_datetime(self.accounted_at, "accounted_at"))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(
            self,
            "evidence_snapshot",
            safe_snapshot(self.evidence_snapshot, field_name="evidence_snapshot"),
        )

    # 业务意图：带符号金额（冲正为负）.
    @property
    def signed_quota_eq_amount(self) -> Decimal:
        """带符号金额（冲正为负）."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return -self.quota_eq_amount if self.accounting_kind is AccountingKind.REVERSAL else self.quota_eq_amount

    # 业务意图：返回填充持久化 id 的新事实。
    def with_id(self, fact_id: int) -> UsageFact:
        """返回填充持久化 id 的新事实。"""
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(fact_id, "usage_record_id")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return replace(self, id=fact_id)

    # 业务意图：返回用于哈希的完整载荷视图。
    def payload(self) -> dict[str, Any]:
        """返回用于哈希的完整载荷视图。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "context": self.context.to_json(),
            "accounting_kind": self.accounting_kind.value,
            "fact_key": self.fact_key,
            "raw_usage_snapshot": self.raw_usage.to_json(),
            "normalized_quantity_snapshot": self.normalized_quantities.to_json(),
            "usage_normalization_version": self.usage_normalization_version,
            "governance_pricing_snapshot": (
                dict(self.governance_pricing_snapshot) if self.governance_pricing_snapshot is not None else None
            ),
            "quota_eq_amount": format(self.quota_eq_amount, "f"),
            "usage_quality": self.usage_quality.value,
            "evidence_mode": self.evidence_mode.value,
            "evidence_snapshot": dict(self.evidence_snapshot),
            "accounted_at": self.accounted_at,
            "reversal_of_id": self.reversal_of_id,
            "replacement_of_id": self.replacement_of_id,
            "correction_group_key": self.correction_group_key,
        }


# 业务意图：纠正聚合：目标事实 + 冲正 + 替换。
@dataclass(frozen=True)
class UsageCorrection:
    """纠正聚合：目标事实 + 冲正 + 替换。"""

    # 准备 reversal，作为当前流程的中间状态或输出数据。
    reversal: UsageFact
    # 准备 replacement，作为当前流程的中间状态或输出数据。
    replacement: UsageFact

    # 业务意图：校验纠正三元组关系。
    def __post_init__(self) -> None:
        """校验纠正三元组关系。"""
        # reversal/replacement 必须分别是对应会计类型。
        if self.reversal.accounting_kind is not AccountingKind.REVERSAL:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("correction reversal has invalid kind")
        # 根据 self.replacement.accounting_kind is not AccountingKind.REPLACEMENT 选择对应业务分支。
        if self.replacement.accounting_kind is not AccountingKind.REPLACEMENT:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("correction replacement has invalid kind")
        # 两条事实共享 correction group，便于审计和幂等查找。
        if self.reversal.correction_group_key != self.replacement.correction_group_key:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("correction facts must share correction_group_key")
        # 冲正和替换必须指向同一个原始事实。
        if self.reversal.reversal_of_id != self.replacement.replacement_of_id:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("correction facts must target the same fact")


# 业务意图：领域事件 outbox 记录，供异步投递。
@dataclass(frozen=True)
class OutboxRecord:
    """领域事件 outbox 记录，供异步投递。"""

    # 准备 event_id，作为当前流程的中间状态或输出数据。
    event_id: str
    # 准备 enterprise_id，作为当前流程的中间状态或输出数据。
    enterprise_id: int
    # 准备 aggregate_id，作为当前流程的中间状态或输出数据。
    aggregate_id: str
    # 准备 event_type，作为当前流程的中间状态或输出数据。
    event_type: str
    # 准备 payload_version，作为当前流程的中间状态或输出数据。
    payload_version: int
    # 准备 payload_hash，作为当前流程的中间状态或输出数据。
    payload_hash: str
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload: Mapping[str, Any]
    # 准备 occurred_at，作为当前流程的中间状态或输出数据。
    occurred_at: datetime
    # 准备 correction_group_key，作为当前流程的中间状态或输出数据。
    correction_group_key: str | None = None
    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int | None = None

    # 业务意图：校验 outbox 字段。
    def __post_init__(self) -> None:
        """校验 outbox 字段。"""
        # 调用 sha256_hex 完成当前阶段的外部交互或状态处理。
        sha256_hex(self.event_id, "event_id")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.enterprise_id, "enterprise_id")
        # aggregate_id 是 outbox 聚合键，不能为空且长度受持久化字段限制。
        if not self.aggregate_id or len(self.aggregate_id) > 128:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("aggregate_id is invalid")
        # 调用 safe_code 完成当前阶段的外部交互或状态处理。
        safe_code(self.event_type, "event_type")
        # 调用 positive_int 完成当前阶段的外部交互或状态处理。
        positive_int(self.payload_version, "payload_version")
        # 调用 sha256_hex 完成当前阶段的外部交互或状态处理。
        sha256_hex(self.payload_hash, "payload_hash")
        # 新事件可没有数据库 id；恢复已有事件时 id 必须为正整数。
        if self.id is not None:
            # 调用 positive_int 完成当前阶段的外部交互或状态处理。
            positive_int(self.id, "outbox_id")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "payload", safe_snapshot(self.payload, field_name="outbox_payload"))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "occurred_at", utc_datetime(self.occurred_at, "occurred_at"))


# 业务意图：用量事实仓储端口。
class AccountingFactRepository(Protocol):
    """用量事实仓储端口。"""

    # 业务意图：按 id 获取事实。
    async def get_fact(self, enterprise_id: int, fact_id: int) -> UsageFact | None:
        """按 id 获取事实。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：按 fact_key 获取事实。
    async def get_fact_by_key(self, enterprise_id: int, fact_key: str) -> UsageFact | None:
        """按 fact_key 获取事实。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：追加事实。
    async def append_fact(self, fact: UsageFact) -> UsageFact:
        """追加事实。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    async def get_usage_outbox(self, enterprise_id: int, fact_id: int) -> OutboxRecord | None:
        """Read the original usage event by its immutable fact identity."""
        ...

    # 业务意图：追加 outbox。
    async def append_outbox(self, event: OutboxRecord) -> OutboxRecord:
        """追加 outbox。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：是否已纠正目标事实。
    async def apply_estimate_correction(self, target: UsageFact, reversal: UsageFact, replacement: UsageFact) -> None:
        """Move the original estimate to the exact amount alongside the immutable facts."""
        ...

    async def correction_exists(self, enterprise_id: int, target_fact_id: int) -> bool:
        """是否已纠正目标事实。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：会计工作单元端口。
class AccountingUnitOfWork(Protocol):
    """会计工作单元端口。"""

    # 准备 repository，作为当前流程的中间状态或输出数据。
    repository: AccountingFactRepository

    # 业务意图：进入工作单元。
    async def __aenter__(self) -> AccountingUnitOfWork:
        """进入工作单元。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：退出工作单元。
    async def __aexit__(self, exc_type, exc, traceback) -> bool | None:
        """退出工作单元。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：提交。
    async def commit(self) -> None:
        """提交。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...

    # 业务意图：回滚。
    async def rollback(self) -> None:
        """回滚。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：工作单元工厂端口。
class AccountingUnitOfWorkFactory(Protocol):
    """工作单元工厂端口。"""

    # 业务意图：创建工作单元。
    def __call__(self) -> AccountingUnitOfWork:
        """创建工作单元。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ALIAS_NORMALIZATION_VERSION",
    "AMOUNT_QUANTUM",
    "DIMENSION_UNITS",
    "TOKEN_DIMENSIONS",
    "USAGE_NORMALIZATION_VERSION",
    "VALUATION_FORMULA_VERSION",
    "VALUATION_ROUNDING_MODE",
    "AccountingError",
    "AccountingFactRepository",
    "AccountingKind",
    "AccountingScope",
    "AccountingUnitOfWork",
    "AccountingUnitOfWorkFactory",
    "AttemptStatus",
    "CollectionAliasIdentity",
    "EvidenceMode",
    "FactConflictError",
    "ImmutableFactError",
    "IncompleteRateCatalogError",
    "ModelCollectionIdentity",
    "ModelIdentitySnapshot",
    "ModelMappingError",
    "NormalizedQuantitySnapshot",
    "OutboxRecord",
    "QuotaTarget",
    "RateCatalogError",
    "RawUsageSnapshot",
    "RequestStatus",
    "ScopeSnapshot",
    "UsageCorrection",
    "UsageFact",
    "UsageFactContext",
    "UsageNormalizationResult",
    "UsageQuality",
    "canonical_digest",
    "decimal_value",
    "nonnegative_int",
    "parse_window_time",
    "positive_int",
    "quantize_amount",
    "request_id",
    "safe_code",
    "safe_snapshot",
    "sha256_hex",
    "utc_datetime",
]
