"""经校验的额度来源定义与主动 HTTP 采集运行时。

负责：轮询策略/请求定义校验、受限 JSONPath 映射、DNS 公网解析、
上游响应归一为 ``QuotaObservationResult``。不负责落库与消费侧结算。
"""

# 模块说明：实现 source 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Mapping, Sequence 依赖，使 source 使用标准接口完成其职责
from collections.abc import Mapping, Sequence

# 装配 dataclass, field 依赖，使 source 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 UTC, datetime, timedelta 依赖，使 source 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal, InvalidOperation 依赖，使 source 使用标准接口完成其职责
from decimal import Decimal, InvalidOperation

# 装配 parsedate_to_datetime 依赖，使 source 使用标准接口完成其职责
from email.utils import parsedate_to_datetime

# 装配 hashlib 依赖，使 source 使用标准接口完成其职责
import hashlib

# 装配 ipaddress 依赖，使 source 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 source 使用标准接口完成其职责
import json

# 装配 re 依赖，使 source 使用标准接口完成其职责
import re

# 装配 MappingProxyType 依赖，使 source 使用标准接口完成其职责
from types import MappingProxyType

# 装配 Any, Protocol 依赖，使 source 使用标准接口完成其职责
from typing import Any, Protocol

# 装配 urlsplit 依赖，使 source 使用标准接口完成其职责
from urllib.parse import urlsplit

# 复用共享边界 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaAcquisitionMode,
    QuotaAuthScheme,
    QuotaDataQuality,
    QuotaErrorCategory,
    QuotaFailure,
    QuotaFetchRequest,
    QuotaObservationResult,
    QuotaObservationSource,
    QuotaObservationStatus,
    QuotaResourceKey,
    QuotaResourceMode,
    QuotaTransport,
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
    utc_datetime,
)

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_now as _utc_now


# 调用 compile 获取 _HEADER_RE，供后续业务分支继续处理。
_HEADER_RE = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,64}")
# 调用 compile 获取 _FIELD_RE，供后续业务分支继续处理。
_FIELD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,63}")
# 调用 compile 获取 _RESOURCE_RE，供后续业务分支继续处理。
_RESOURCE_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,127}")
# 调用 compile 获取 _TARGET_RE，供后续业务分支继续处理。
_TARGET_RE = re.compile(
    r"(five_hour|weekly|monthly|balance)(?::([A-Za-z][A-Za-z0-9_.:-]{0,127}))?\."
    r"(status|available|utilization|limit_value|used_value|remaining_value|unit|reset_at|"
    r"granted_value|topped_up_value|percent|window_start|request_count|field_[a-z][a-z0-9_]{0,31})"
)
# 调用 compile 获取 _FILTER_RE，供后续业务分支继续处理。
_FILTER_RE = re.compile(r"\?\(@\.([A-Za-z_][A-Za-z0-9_-]{0,63})\s*==\s*(['\"])([A-Za-z0-9_.:\- ]{1,128})\2\)")
# 调用 frozenset 获取 _FORBIDDEN_HEADERS，供后续业务分支继续处理。
_FORBIDDEN_HEADERS = frozenset(
    # 禁止用户直接配置这些头；鉴权头由运行时按 auth_scheme 注入
    {
        "authorization",
        "connection",
        "content-length",
        "cookie",
        "host",
        "proxy-authorization",
        "transfer-encoding",
        "x-api-key",
    }
)
# 调用 object 获取 _MISSING，供后续业务分支继续处理。
_MISSING = object()

# JSONPath 读取缺失字段的哨兵值，与 None 区分（None 可能是合法 JSON null）


class QuotaSourceConfigurationError(ValueError):
    """来源配置非法；code 是供 API/轮询使用的稳定错误码。"""

    # 业务意图：保存 code 并作为异常消息.
    def __init__(self, code: str, *, detail: str | None = None) -> None:
        """保存 code 并作为异常消息."""
        # 准备 self.code，作为当前流程的中间状态或输出数据。
        self.code = code
        # 准备 self.detail，作为当前流程的中间状态或输出数据。
        self.detail = detail
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(code if not detail else f"{code}:{detail}")


# 业务意图：主动轮询策略：间隔、新鲜度宽限、失败退避与 jitter.
@dataclass(frozen=True)
class SourcePollPolicy:
    """主动轮询策略：间隔、新鲜度宽限、失败退避与 jitter."""

    # 准备 poll_enabled，作为当前流程的中间状态或输出数据。
    poll_enabled: bool = True
    # 准备 interval_seconds，作为当前流程的中间状态或输出数据。
    interval_seconds: int = 21600
    # 准备 freshness_grace_seconds，作为当前流程的中间状态或输出数据。
    freshness_grace_seconds: int = 900
    # 准备 failure_retry_min_seconds，作为当前流程的中间状态或输出数据。
    failure_retry_min_seconds: int = 60
    # 准备 failure_retry_max_seconds，作为当前流程的中间状态或输出数据。
    failure_retry_max_seconds: int = 3600
    # 调用 Decimal 获取 jitter_ratio，供后续业务分支继续处理。
    jitter_ratio: Decimal = Decimal("0.1")

    # 业务意图：校验轮询间隔、退避上下限与 jitter_ratio 范围.
    def __post_init__(self) -> None:
        """校验轮询间隔、退避上下限与 jitter_ratio 范围."""
        # poll_enabled 必须是布尔值，避免把任意 truthy 配置当成启停开关。
        if not isinstance(self.poll_enabled, bool):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_poll_policy_invalid")
        # 逐项校验轮询间隔、宽限和失败重试的上下限，防止产生过密或无界调度。
        for field_name, minimum, maximum in (
            ("interval_seconds", 60, 604800),
            ("freshness_grace_seconds", 0, 604800),
            ("failure_retry_min_seconds", 10, 86400),
            ("failure_retry_max_seconds", 10, 604800),
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, field_name)
            # bool 不是合法整数；每个值必须落在该字段定义的闭区间内。
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_poll_policy_invalid")
        # 最大重试间隔不能小于最小重试间隔，否则退避窗口方向相反。
        if self.failure_retry_max_seconds < self.failure_retry_min_seconds:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_poll_policy_invalid")
        # jitter 只能是有限 Decimal 且位于 [0, 0.5]，避免随机扰动超过基础周期一半。
        if (
            not isinstance(self.jitter_ratio, Decimal)
            or not self.jitter_ratio.is_finite()
            or not Decimal("0") <= self.jitter_ratio <= Decimal("0.5")
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_poll_policy_invalid")

    # 业务意图：数据认为新鲜的总秒数 = interval + grace.
    @property
    def freshness_seconds(self) -> int:
        """数据认为新鲜的总秒数 = interval + grace."""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.interval_seconds + self.freshness_grace_seconds


# 业务意图：主动 HTTP 请求定义：method/url/auth/headers.
@dataclass(frozen=True)
class ActiveHttpRequestDefinition:
    """主动 HTTP 请求定义：method/url/auth/headers."""

    # 准备 method，作为当前流程的中间状态或输出数据。
    method: str
    # 准备 url，作为当前流程的中间状态或输出数据。
    url: str
    # 准备 auth_scheme，作为当前流程的中间状态或输出数据。
    auth_scheme: QuotaAuthScheme
    # 调用 field 获取 headers，供后续业务分支继续处理。
    headers: Mapping[str, str] = field(default_factory=dict)

    # 业务意图：规范化 method 为大写并校验 URL/auth.
    def __post_init__(self) -> None:
        """规范化 method 为大写并校验 URL/auth."""
        # 非字符串 method 归一为空串后必然失败；合法值统一保存为大写。
        method = self.method.upper() if isinstance(self.method, str) else ""
        # 根据 method not in {'GET', 'POST'} 选择对应业务分支。
        if method not in {"GET", "POST"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_method_invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "method", method)
        # URL 必须是非空且长度受限的字符串；scheme/host/SSRF 细节由 validator 再检查。
        if not isinstance(self.url, str) or not self.url or len(self.url) > 2048:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_url_invalid")
        # 根据 not isinstance(self.auth_scheme, QuotaAuthScheme) 选择对应业务分支。
        if not isinstance(self.auth_scheme, QuotaAuthScheme):
            # 允许持久化字符串在边界转成枚举，无法识别的值转换为稳定配置错误。
            try:
                # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                object.__setattr__(self, "auth_scheme", QuotaAuthScheme(self.auth_scheme))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError as exc:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_auth_scheme_invalid") from exc
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "headers", MappingProxyType(dict(self.headers)))


# 业务意图：完整来源定义（可持久化配置的内存形态）.
@dataclass(frozen=True)
class QuotaSourceDefinition:
    """完整来源定义（可持久化配置的内存形态）."""

    # 准备 provider_id，作为当前流程的中间状态或输出数据。
    provider_id: int
    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str
    # 准备 version，作为当前流程的中间状态或输出数据。
    version: int
    # 准备 resource_mode，作为当前流程的中间状态或输出数据。
    resource_mode: QuotaResourceMode
    # 准备 acquisition_mode，作为当前流程的中间状态或输出数据。
    acquisition_mode: QuotaAcquisitionMode
    # 准备 request，作为当前流程的中间状态或输出数据。
    request: ActiveHttpRequestDefinition | None
    # 准备 response_mapping，作为当前流程的中间状态或输出数据。
    response_mapping: Mapping[str, Mapping[str, Any]]
    # 准备 host_allowlist，作为当前流程的中间状态或输出数据。
    host_allowlist: frozenset[str]
    # 调用 field 获取 poll_policy，供后续业务分支继续处理。
    poll_policy: SourcePollPolicy = field(default_factory=SourcePollPolicy)
    # 准备 timeout_ms，作为当前流程的中间状态或输出数据。
    timeout_ms: int = 5000
    # 准备 max_response_bytes，作为当前流程的中间状态或输出数据。
    max_response_bytes: int = 262144

    # 业务意图：校验名称/版本/模式/超时/映射上限.
    def __post_init__(self) -> None:
        """校验名称/版本/模式/超时/映射上限."""
        # provider_id 是供应商关联主键，必须排除 bool 并为正整数。
        if isinstance(self.provider_id, bool) or not isinstance(self.provider_id, int) or self.provider_id <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_provider_invalid")
        # name 必须非空、长度受限且不含控制字符，strip 后作为 source 标识的一部分。
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or len(self.name) > 64
            or any(ord(character) < 0x20 for character in self.name)
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_name_invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "name", self.name.strip())
        # 版本号用于 source_version 和缓存/持久化幂等，必须是正整数。
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_version_invalid")
        # 遍历 (('resource_mode', QuotaResourceMode), ('acquisition_mode', QuotaAcquis…，逐项执行当前集合的处理逻辑。
        for field_name, enum_type in (
            ("resource_mode", QuotaResourceMode),
            ("acquisition_mode", QuotaAcquisitionMode),
        ):
            # 调用 getattr 获取 value，供后续业务分支继续处理。
            value = getattr(self, field_name)
            # 允许底层字符串在边界转换成对应枚举；转换失败则拒绝整个来源定义。
            if not isinstance(value, enum_type):
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
                    object.__setattr__(self, field_name, enum_type(value))
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except ValueError as exc:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise QuotaSourceConfigurationError(f"quota_source_{field_name}_invalid") from exc
        # timeout_ms 约束单次请求等待时间，避免来源配置制造无界连接等待。
        if (
            isinstance(self.timeout_ms, bool)
            or not isinstance(self.timeout_ms, int)
            or not 100 <= self.timeout_ms <= 30000
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_timeout_invalid")
        # 响应体上限必须是正整数且不超过 1 MiB，配合 transport 防止内存无界增长。
        if (
            isinstance(self.max_response_bytes, bool)
            or not isinstance(self.max_response_bytes, int)
            or not 1 <= self.max_response_bytes <= 1048576
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_response_size_invalid")
        # 调用 dict 获取 mapping，供后续业务分支继续处理。
        mapping = dict(self.response_mapping)
        # mapping 数量受限，避免单个来源配置产生过多 JSONPath 解析和资源投影。
        if len(mapping) > 128 or any(not isinstance(entry, Mapping) for entry in mapping.values()):
            raise QuotaSourceConfigurationError("quota_source_mapping_invalid")
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "response_mapping", MappingProxyType(mapping))
        # 调用 __setattr__ 完成当前阶段的外部交互或状态处理。
        object.__setattr__(self, "host_allowlist", frozenset(self.host_allowlist))


# 业务意图：JSONPath 对象字段访问令牌.
@dataclass(frozen=True)
class _FieldToken:
    """JSONPath 对象字段访问令牌."""

    # 准备 name，作为当前流程的中间状态或输出数据。
    name: str


# 业务意图：JSONPath 数组下标令牌.
@dataclass(frozen=True)
class _IndexToken:
    """JSONPath 数组下标令牌."""

    # 准备 index，作为当前流程的中间状态或输出数据。
    index: int


# 业务意图：JSONPath 过滤令牌：``[?(@.field==value)]``.
@dataclass(frozen=True)
class _FilterToken:
    """JSONPath 过滤令牌：``[?(@.field==value)]``."""

    # 准备 field_name，作为当前流程的中间状态或输出数据。
    field_name: str
    # 准备 expected，作为当前流程的中间状态或输出数据。
    expected: str


# 准备 JsonPathToken，作为当前流程的中间状态或输出数据。
JsonPathToken = _FieldToken | _IndexToken | _FilterToken


# 业务意图：受限 JSONPath：仅支持字段/下标/简单等值过滤，防止任意脚本化.
@dataclass(frozen=True)
class RestrictedJsonPath:
    """受限 JSONPath：仅支持字段/下标/简单等值过滤，防止任意脚本化."""

    # 准备 expression，作为当前流程的中间状态或输出数据。
    expression: str
    # 准备 tokens，作为当前流程的中间状态或输出数据。
    tokens: tuple[JsonPathToken, ...]

    # 业务意图：编译 ``$.a.b[0][?(@.k=="v")]`` 形式表达式.
    @classmethod
    def compile(cls, expression: object) -> RestrictedJsonPath:
        """编译 ``$.a.b[0][?(@.k=="v")]`` 形式表达式.

        Args:
            expression: 以 $ 开头的路径字符串。

        Returns:
            编译后的 RestrictedJsonPath。

        Raises:
            QuotaSourceConfigurationError: 语法非法或过深。
        """
        # 路径必须是有限长度的字符串并以 $ 根符号开头，拒绝空值和任意脚本表达式。
        if not isinstance(expression, str) or not expression.startswith("$") or len(expression) > 512:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
        # 准备 tokens，作为当前流程的中间状态或输出数据。
        tokens: list[JsonPathToken] = []
        # 准备 index，作为当前流程的中间状态或输出数据。
        index = 1
        # 按字符位置逐段解析路径；每轮必须消费一个字段或下标/过滤片段。
        while index < len(expression):
            # 点号后解析字段名或数字下标，字段字符集受 _FIELD_RE 限制。
            if expression[index] == ".":
                # 准备 index，作为当前流程的中间状态或输出数据。
                index += 1
                # 准备 start，作为当前流程的中间状态或输出数据。
                start = index
                # 持续处理当前状态，直到业务退出条件成立。
                while index < len(expression) and (expression[index].isalnum() or expression[index] in "_-"):
                    # 准备 index，作为当前流程的中间状态或输出数据。
                    index += 1
                # 准备 value，作为当前流程的中间状态或输出数据。
                value = expression[start:index]
                # 点号后没有内容时路径不完整，立即拒绝。
                if not value:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
                # 根据 value.isdigit() 选择对应业务分支。
                if value.isdigit():
                    # 全数字片段解释为序列下标。
                    tokens.append(_IndexToken(int(value)))
                # 根据 _FIELD_RE.fullmatch(value) 选择对应业务分支。
                elif _FIELD_RE.fullmatch(value):
                    # 其他合法片段解释为对象字段。
                    tokens.append(_FieldToken(value))
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 既不是数字下标也不是合法字段名时结束编译并报告语法错误。
                    raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
            # 根据 expression[index] == '[' 选择对应业务分支。
            elif expression[index] == "[":
                # 方括号必须在后续找到闭合 ]，body 再按数字下标或等值过滤解析。
                close = expression.find("]", index + 1)
                # 根据 close < 0 选择对应业务分支。
                if close < 0:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
                # 准备 body，作为当前流程的中间状态或输出数据。
                body = expression[index + 1 : close]
                # 根据 body.isdigit() 选择对应业务分支。
                if body.isdigit():
                    # 方括号纯数字表示数组下标。
                    tokens.append(_IndexToken(int(body)))
                # 处理前置分支未命中后的兜底路径，并完成必要收尾。
                else:
                    # 非数字 body 只能匹配受限的 @.field == literal 过滤表达式。
                    matched = _FILTER_RE.fullmatch(body)
                    # 根据 matched is None 选择对应业务分支。
                    if matched is None:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    tokens.append(_FilterToken(matched.group(1), matched.group(3)))
                # 准备 index，作为当前流程的中间状态或输出数据。
                index = close + 1
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 当前字符既不是点号也不是左方括号，无法继续解析受限语法。
                raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
            # 限制 token 数量，防止过深路径消耗过多解析和读取资源。
            if len(tokens) > 24:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
        # 根符号之后至少要有一个访问令牌，单独的 "$" 不表示可读取字段。
        if not tokens:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_json_path_invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return cls(expression, tuple(tokens))

    # 业务意图：从 payload 读取值；缺失路径返回 _MISSING.
    def read(self, payload: Mapping[str, Any]) -> object:
        """从 payload 读取值；缺失路径返回 _MISSING."""
        # 准备 current，作为当前流程的中间状态或输出数据。
        current: object = payload
        # 逐令牌推进 current；任何类型不匹配、越界或过滤无命中都返回缺失哨兵。
        for token in self.tokens:
            # 根据 isinstance(token, _FieldToken) 选择对应业务分支。
            if isinstance(token, _FieldToken):
                # 字段令牌要求当前值为 Mapping 且包含目标字段。
                if not isinstance(current, Mapping) or token.name not in current:
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return _MISSING
                # 准备 current，作为当前流程的中间状态或输出数据。
                current = current[token.name]
            # 根据 isinstance(token, _IndexToken) 选择对应业务分支。
            elif isinstance(token, _IndexToken):
                # 下标令牌要求当前值是非字符串 Sequence，且下标落在范围内。
                if (
                    not isinstance(current, Sequence)
                    or isinstance(current, (str, bytes, bytearray))
                    or token.index >= len(current)
                ):
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return _MISSING
                # 准备 current，作为当前流程的中间状态或输出数据。
                current = current[token.index]
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 过滤令牌只对非字符串 Sequence 生效，逐项寻找字段值等于 expected 的 Mapping。
                if not isinstance(current, Sequence) or isinstance(current, (str, bytes, bytearray)):
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return _MISSING
                # 调用 next 获取 current，供后续业务分支继续处理。
                current = next(
                    (
                        item
                        for item in current
                        if isinstance(item, Mapping) and str(item.get(token.field_name)) == token.expected
                    ),
                    _MISSING,
                )
                # 没有元素满足过滤条件时保留缺失语义，而不是返回 None（None 可能是合法值）。
                if current is _MISSING:
                    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                    return _MISSING
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return current


# 业务意图：编译后的单字段映射：资源键 + 字段名 + JSONPath.
@dataclass(frozen=True)
class CompiledResourceMapping:
    """编译后的单字段映射：资源键 + 字段名 + JSONPath."""

    # 准备 resource_key，作为当前流程的中间状态或输出数据。
    resource_key: QuotaResourceKey
    # 准备 field_name，作为当前流程的中间状态或输出数据。
    field_name: str
    # 准备 path，作为当前流程的中间状态或输出数据。
    path: RestrictedJsonPath
    # 展示元数据随企业映射保存；不参与额度推算。
    label: str = ""
    # 保存 data_type 的阶段状态，供 source 后续判断与输出复用
    data_type: str = "raw"
    # 保存 unit 的阶段状态，供 source 后续判断与输出复用
    unit: str = ""


def extract_response_fields(
    mappings: tuple[CompiledResourceMapping, ...],
    payload: Mapping[str, Any],
) -> tuple[dict[QuotaResourceKey, dict[str, Any]], int]:
    """按相同规则为真实查询和配置预览提取上游原值。"""
    # 缺失与 null 都保留原始语义；不通过 truthiness 丢失 0 或 False。
    groups: dict[QuotaResourceKey, dict[str, Any]] = {}
    # 保存 missing_count 的阶段状态，供 extract_response_fields 后续判断与输出复用
    missing_count = 0
    # 逐轮处理 mappings，使 extract_response_fields 按声明的范围推进
    for mapping in mappings:
        # 保存 value 的本次读取快照，后续校验以同一份输入为准
        value = mapping.path.read(payload)
        # 通过 groups.setdefault 维护 extract_response_fields 的阶段集合，使后续成员处理基于最新状态
        groups.setdefault(mapping.resource_key, {})
        # 依据 value、_MISSING 区分处理路径，保证 extract_response_fields 只执行适用分支
        if value is _MISSING:
            # 推进 missing_count 的累计状态，让后续判定包含本轮处理结果
            missing_count += 1
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 显式类型只校验，不把数字字符串改写为另一个展示值。
        if value is not None:
            # 用 isinstance、value、dict、list 守住此处前置约束，不满足合法路径时立即拒绝继续
            if isinstance(value, (dict, list)):
                # 终止 extract_response_fields 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("mapped field must be a scalar")
            # 依据 mapping.data_type 区分处理路径，保证 extract_response_fields 只执行适用分支
            if mapping.data_type == "number":
                # 调用 ActiveHttpQuotaSource._decimal 完成 extract_response_fields 此阶段的边界操作
                ActiveHttpQuotaSource._decimal(value)
            # 依据 mapping.data_type 区分处理路径，保证 extract_response_fields 只执行适用分支
            elif mapping.data_type == "time":
                # 调用 ActiveHttpQuotaSource._datetime 完成 extract_response_fields 此阶段的边界操作
                ActiveHttpQuotaSource._datetime(value)
            # 用 mapping.data_type、isinstance、value、bool 守住此处前置约束，不满足合法路径时立即拒绝继续
            elif mapping.data_type == "boolean" and not isinstance(value, bool):
                # 终止 extract_response_fields 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("mapped field must be boolean")
            # 用 mapping.data_type、isinstance、value、str 守住此处前置约束，不满足合法路径时立即拒绝继续
            elif mapping.data_type == "text" and not isinstance(value, str):
                # 终止 extract_response_fields 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("mapped field must be text")
        # 保存 groups[mapping.resource_key][mapping.field_name] 的阶段状态，供 extract_response_fields 后续判断与输出复用
        groups[mapping.resource_key][mapping.field_name] = value
    # 将 groups、missing_count 交还调用方，作为 extract_response_fields 的处理结果
    return groups, missing_count


def reported_field_attributes(
    values: Mapping[str, Any],
    mappings: tuple[CompiledResourceMapping, ...],
) -> dict[str, str | int | bool | Decimal | None]:
    """保存已配置字段原值及展示元数据，供账号列表和详情共同使用。"""
    # 使用有界标量元数据，不复制可能包含敏感数据的完整响应。
    result: dict[str, str | int | bool | Decimal | None] = {"data_origin": "upstream"}
    # 逐轮处理 mappings，使 reported_field_attributes 按声明的范围推进
    for mapping in mappings:
        # 保存 name 的阶段状态，供 reported_field_attributes 后续判断与输出复用
        name = mapping.field_name
        # 经 values.get 取得 value，供 reported_field_attributes 后续步骤使用
        value = values.get(name)
        # 依据 isinstance、value、float、datetime 区分处理路径，保证 reported_field_attributes 只执行适用分支
        if isinstance(value, (float, datetime)):
            # 保存 value 的阶段状态，供 reported_field_attributes 后续判断与输出复用
            value = str(value) if isinstance(value, float) else value.isoformat()
        # 保存 result[f'reported_{name}'] 的阶段状态，供 reported_field_attributes 后续判断与输出复用
        result[f"reported_{name}"] = value
        # 保存 result[f'label_{name}'] 的阶段状态，供 reported_field_attributes 后续判断与输出复用
        result[f"label_{name}"] = mapping.label
        # 保存 result[f'display_unit_{name}'] 的阶段状态，供 reported_field_attributes 后续判断与输出复用
        result[f"display_unit_{name}"] = mapping.unit
        # 保存 result[f'field_type_{name}'] 的阶段状态，供 reported_field_attributes 后续判断与输出复用
        result[f"field_type_{name}"] = mapping.data_type
    # 将 result 交还调用方，作为 reported_field_attributes 的处理结果
    return result


# 业务意图：主机名解析协议（生产用传输，测试用静态桩）.
class HostResolver(Protocol):
    """主机名解析协议（生产用传输，测试用静态桩）."""

    # 业务意图：解析 hostname 为 IP 字符串序列.
    async def resolve(self, hostname: str) -> Sequence[str]:
        """解析 hostname 为 IP 字符串序列."""
        # 执行当前表达式，保持其副作用和初始化时序。
        ...


# 业务意图：校验通过后的来源：定义 + 批准 IP + 编译映射.
@dataclass(frozen=True)
class ValidatedQuotaSource:
    """校验通过后的来源：定义 + 批准 IP + 编译映射."""

    # 准备 definition，作为当前流程的中间状态或输出数据。
    definition: QuotaSourceDefinition
    # 准备 approved_ips，作为当前流程的中间状态或输出数据。
    approved_ips: tuple[str, ...]
    # 准备 mappings，作为当前流程的中间状态或输出数据。
    mappings: tuple[CompiledResourceMapping, ...]


# 业务意图：校验来源定义的安全与一致性（URL/allowlist/DNS/mapping）.
class QuotaSourceValidator:
    """校验来源定义的安全与一致性（URL/allowlist/DNS/mapping）."""

    # 业务意图：注入主机解析器.
    def __init__(self, resolver: HostResolver | None = None) -> None:
        """注入主机解析器."""
        # 准备 self._resolver，作为当前流程的中间状态或输出数据。
        self._resolver = resolver

    # 业务意图：按采集模式校验定义并解析目标 host 的公网 IP.
    async def validate(self, definition: QuotaSourceDefinition) -> ValidatedQuotaSource:
        """按采集模式校验定义并解析目标 host 的公网 IP.

        Args:
            definition: 来源定义。

        Returns:
            ValidatedQuotaSource。

        Raises:
            QuotaSourceConfigurationError: 模式/请求/映射/DNS 不合法。
        """
        # 用 definition.request、definition.response_mapping 守住此处前置约束，不满足合法路径时立即拒绝继续
        if definition.request is None or not definition.response_mapping:
            # 终止 validate 此条失败路径，将异常交给调用方决定后续处理
            raise QuotaSourceConfigurationError("quota_source_active_definition_incomplete")
        # 经 self._validate_request 取得 hostname，供 validate 后续步骤使用
        hostname = self._validate_request(definition)
        # 按查询约定提取 mappings，让后续逻辑区分空结果和实际记录
        mappings = self.compile_mappings(definition)
        # 保存 approved_ips 的阶段状态，供 validate 后续判断与输出复用
        approved_ips = () if self._resolver is None else await self._resolve_public_addresses(hostname)
        # 将 ValidatedQuotaSource、definition、approved_ips、mappings 交还调用方，作为 validate 的处理结果
        return ValidatedQuotaSource(definition, approved_ips, mappings)

    # 业务意图：校验 HTTPS URL、host 白名单与非敏感请求头，返回正规化 hostname.
    def _validate_request(self, definition: QuotaSourceDefinition) -> str:
        """校验 HTTPS URL、host 白名单与非敏感请求头，返回正规化 hostname."""
        # active 校验已要求 request 存在；断言保护该内部契约后再访问 URL。
        assert definition.request is not None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 urlsplit 获取 parsed，供后续业务分支继续处理。
            parsed = urlsplit(definition.request.url)
            # 准备 port，作为当前流程的中间状态或输出数据。
            port = parsed.port
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError as exc:
            # 非法端口等 urlsplit 错误转换为稳定来源配置错误。
            raise QuotaSourceConfigurationError("quota_source_url_invalid") from exc
        # 只允许 HTTPS、无认证信息/query/fragment，且端口只能省略或使用 443。
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or parsed.query
            or port not in {None, 443}
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_url_invalid")
        # 调用 _normalize_hostname 获取 hostname，供后续业务分支继续处理。
        hostname = self._normalize_hostname(parsed.hostname)
        # 调用 _reject_private_hostname 完成当前阶段的外部交互或状态处理。
        self._reject_private_hostname(hostname)
        # allowlist 经过同样 IDNA 规范化后必须非空且包含请求 hostname。
        allowlist = {self._normalize_hostname(value) for value in definition.host_allowlist}
        # 根据 not allowlist or hostname not in allowlist 选择对应业务分支。
        if not allowlist or hostname not in allowlist:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_host_not_allowed")
        # 逐个检查自定义 Header 的名称、值和占位符，禁止敏感头与 CRLF 注入。
        for name, value in definition.request.headers.items():
            # Header 名称必须符合受限字符集。
            if not isinstance(name, str) or not _HEADER_RE.fullmatch(name):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_header_invalid")
            # 认证/连接控制类 Header 只能由运行时决定，配置侧不能覆盖。
            if name.lower() in _FORBIDDEN_HEADERS:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_sensitive_header_forbidden")
            # Header 值长度受限且不能含回车换行，避免响应头注入或协议破坏。
            if not isinstance(value, str) or len(value) > 1024 or any(char in value for char in "\r\n"):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_header_invalid")
            # credential 占位符不能由配置显式写入，鉴权头必须由 auth_scheme 分支注入。
            if "{{credential." in value:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_sensitive_header_forbidden")
            # 调用 replace 获取 rendered，供后续业务分支继续处理。
            rendered = value.replace("{{account.external_id}}", "")
            # 替换允许的外部账户占位符后仍有花括号，说明存在未登记模板。
            if "{{" in rendered or "}}" in rendered:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_header_invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return hostname

    # 业务意图：编译 response_mapping；校验资源模式与目标字段名一致性.
    @staticmethod
    def compile_mappings(definition: QuotaSourceDefinition) -> tuple[CompiledResourceMapping, ...]:
        """编译 response_mapping；校验资源模式与目标字段名一致性."""
        # 准备 compiled，作为当前流程的中间状态或输出数据。
        compiled: list[CompiledResourceMapping] = []
        # 调用 set 获取 seen，供后续业务分支继续处理。
        seen: set[tuple[QuotaResourceKey, str]] = set()
        # 逐项检查配置键和值，并把合法目标转换为可执行的资源映射。
        for target, options in definition.response_mapping.items():
            # 经 options.get 取得 expression，供 compile_mappings 后续步骤使用
            expression = options.get("path")
            # 为 compile_mappings 固定 (label, data_type, unit) 的成员与顺序，后续处理以此集合为边界
            label, data_type, unit = options.get("label", ""), options.get("type", "raw"), options.get("unit", "")
            # 用 data_type、any、set、options、isinstance 守住此处前置约束，不满足合法路径时立即拒绝继续
            if (
                set(options) - {"path", "label", "type", "unit"}
                or not isinstance(data_type, str)
                or data_type not in {"raw", "number", "text", "time", "boolean"}
                or not isinstance(label, str)
                or len(label) > 64
                or not isinstance(unit, str)
                or len(unit) > 24
                or any(ord(char) < 32 for char in label + unit)
            ):
                # 终止 compile_mappings 此条失败路径，将异常交给调用方决定后续处理
                raise QuotaSourceConfigurationError("quota_source_mapping_invalid")
            # 目标必须是 ``window[:resource].field`` 的受限格式，表达式必须是字符串。
            matched = _TARGET_RE.fullmatch(target) if isinstance(target, str) else None
            # 根据 matched is None or not isinstance(expression, str) 选择对应业务分支。
            if matched is None or not isinstance(expression, str):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_mapping_target_invalid")
            # 调用 QuotaWindowType 获取 window_type，供后续业务分支继续处理。
            window_type = QuotaWindowType(matched.group(1))
            # 准备 resource_code，作为当前流程的中间状态或输出数据。
            resource_code = matched.group(2) or window_type.value
            # balance 资源必须显式提供货币/资源编码，避免不同余额被合并为同一资源。
            if window_type is QuotaWindowType.BALANCE and matched.group(2) is None:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_balance_code_required")
            # 预付余额模式只允许 balance；滚动窗口模式则拒绝 balance 目标。
            if definition.resource_mode is QuotaResourceMode.PREPAID_BALANCE:
                # 当前来源声明为预付余额时，任何窗口键都与来源模式不一致。
                if window_type is not QuotaWindowType.BALANCE:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise QuotaSourceConfigurationError("quota_source_resource_mode_mismatch")
            # 根据 window_type is QuotaWindowType.BALANCE 选择对应业务分支。
            elif window_type is QuotaWindowType.BALANCE:
                # 非预付余额来源只能映射滚动窗口，不能混入 balance 资源。
                raise QuotaSourceConfigurationError("quota_source_resource_mode_mismatch")
            # 资源编码仍需满足长度和字符集限制，防止生成非法资源键。
            if not _RESOURCE_RE.fullmatch(resource_code):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_mapping_target_invalid")
            # 调用 QuotaResourceKey 获取 key，供后续业务分支继续处理。
            key = QuotaResourceKey(window_type, resource_code)
            # 准备 identity，作为当前流程的中间状态或输出数据。
            identity = (key, matched.group(3))
            # 同一资源的同一字段只能出现一次，避免后写映射覆盖先写映射。
            if identity in seen:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError("quota_source_mapping_target_invalid")
            # 调用 add 完成当前阶段的外部交互或状态处理。
            seen.add(identity)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            compiled.append(
                CompiledResourceMapping(
                    key, matched.group(3), RestrictedJsonPath.compile(expression), label, data_type, unit
                )
            )
        # 以资源键和字段名稳定排序，保证返回结果及后续哈希具有确定顺序。
        return tuple(sorted(compiled, key=lambda item: (item.resource_key, item.field_name)))

    # 业务意图：IDNA 正规化并小写化 hostname；拒绝通配符与空标签.
    @staticmethod
    def _normalize_hostname(value: object) -> str:
        """IDNA 正规化并小写化 hostname；拒绝通配符与空标签."""
        # allowlist 和 URL host 都必须是非空字符串，且不能带通配符、斜杠或端口分隔符。
        if not isinstance(value, str) or not value or any(char in value for char in "*/\\:"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_host_allowlist_invalid")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # IDNA 将国际化域名转换为 ASCII，再统一去末尾点和大小写。
            normalized = value.rstrip(".").encode("idna").decode("ascii").lower()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except UnicodeError as exc:
            # 无法编码的域名不能进入 URL/allowlist 比较，转换为稳定配置错误。
            raise QuotaSourceConfigurationError("quota_source_host_allowlist_invalid") from exc
        # 去掉末尾点后仍须存在内容，且点分标签不能为空。
        if not normalized or any(not label for label in normalized.split(".")):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_host_allowlist_invalid")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return normalized

    # 业务意图：在可能跳过 DNS 解析前拒绝 localhost 和字面非公网 IP。
    @staticmethod
    def _reject_private_hostname(hostname: str) -> None:
        """在可能跳过 DNS 解析前拒绝 localhost 和字面非公网 IP。"""
        # 这些本地主机别名不需要解析即可判定为不可访问的内部目标。
        if hostname in {"localhost", "localhost.localdomain"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_private_address_forbidden", detail=hostname)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 若 hostname 是字面 IP，直接进入地址属性校验；域名则走异常分支继续交给 DNS。
            address = ipaddress.ip_address(hostname)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 非字面 IP 不在此处判定，后续 resolver 会给出实际地址并再次校验。
            return
        # 仅允许 global 地址；组播和未指定地址即使被库标记为特殊 global 也必须拒绝。
        if not address.is_global or address.is_multicast or address.is_unspecified:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError(
                "quota_source_private_address_forbidden",
                detail=address.compressed,
            )

    # 业务意图：解析并校验仅含全局可达（公网）地址.
    async def _resolve_public_addresses(self, hostname: str) -> tuple[str, ...]:
        """解析并校验仅含全局可达（公网）地址."""
        # 调用方只有在注入 resolver 时才会进入这里；断言保护该内部调用契约。
        assert self._resolver is not None
        # 准备 values，作为当前流程的中间状态或输出数据。
        values: tuple[str, ...]
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 字面 IP 无需 DNS，先规范化为单元素地址序列。
            values = (str(ipaddress.ip_address(hostname)),)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 域名必须通过注入的 resolver 解析，以便固定本次请求允许连接的地址。
            try:
                # 调用 tuple 获取 values，供后续业务分支继续处理。
                values = tuple(await self._resolver.resolve(hostname))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except QuotaSourceConfigurationError:
                # resolver 已给出的稳定配置错误保持原码，避免丢失校验原因。
                raise
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 其他解析失败统一转为来源 DNS 错误，不把底层实现细节暴露给调用方。
                raise QuotaSourceConfigurationError("quota_source_dns_resolution_failed") from exc
        # 空解析结果无法证明目标可达，因此直接结束校验并拒绝来源。
        if not values:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise QuotaSourceConfigurationError("quota_source_dns_resolution_failed")
        # 调用 set 获取 normalized，供后续业务分支继续处理。
        normalized: set[str] = set()
        # 逐个规范化解析地址并检查其公网属性；任一地址不安全就拒绝整个 host。
        for raw in values:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 ip_address 获取 address，供后续业务分支继续处理。
                address = ipaddress.ip_address(raw)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError as exc:
                # resolver 返回非 IP 文本时无法建立安全连接白名单。
                raise QuotaSourceConfigurationError("quota_source_dns_resolution_failed") from exc
            # 地址必须是全局单播公网地址，不能是内网、组播或未指定地址。
            if not address.is_global or address.is_multicast or address.is_unspecified:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise QuotaSourceConfigurationError(
                    "quota_source_private_address_forbidden",
                    detail=address.compressed,
                )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            normalized.add(address.compressed)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return tuple(sorted(normalized))


# 业务意图：主动 HTTP 额度来源运行时.
class ActiveHttpQuotaSource:
    """主动 HTTP 额度来源运行时.

    生命周期：validate -> 注入鉴权头模板 -> transport.send ->
    2xx 归一资源 / 非 2xx 映射为 failure。
    """

    # 准备 operation，作为当前流程的中间状态或输出数据。
    operation = "quota_source.fetch"

    # 业务意图：绑定定义、校验器与传输，并生成 source_code/version.
    def __init__(
        self,
        definition: QuotaSourceDefinition,
        validator: QuotaSourceValidator,
        transport: QuotaTransport,
        *,
        clock: Any = _utc_now,
    ) -> None:
        """绑定定义、校验器与传输，并生成 source_code/version."""
        # 准备 self.definition，作为当前流程的中间状态或输出数据。
        self.definition = definition
        # 准备 self._validator，作为当前流程的中间状态或输出数据。
        self._validator = validator
        # 准备 self._transport，作为当前流程的中间状态或输出数据。
        self._transport = transport
        # 准备 self._clock，作为当前流程的中间状态或输出数据。
        self._clock = clock
        # 准备 name_digest，作为当前流程的中间状态或输出数据。
        name_digest = hashlib.sha256(definition.name.encode("utf-8")).hexdigest()[:12]
        # 准备 self.source_code，作为当前流程的中间状态或输出数据。
        self.source_code = f"source_{definition.provider_id}_{name_digest}"
        # 准备 self.source_version，作为当前流程的中间状态或输出数据。
        self.source_version = f"v{definition.version}"

    # 业务意图：执行一次主动采集.
    async def fetch(self, request: QuotaFetchRequest) -> QuotaObservationResult:
        """执行一次主动采集.

        Args:
            request: 采集请求（目标账户与原因）。

        Returns:
            成功/部分成功或带 failure 的观测结果（不抛传输层异常）。
        """
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 每次采集都重新校验定义，确保运行期间变更的安全配置不会绕过 validator。
            validated = await self._validator.validate(self.definition)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except QuotaSourceConfigurationError as exc:
            # 配置校验失败属于不可重试的 configuration failure，转为结果供上层落库。
            return self._failure(request, QuotaErrorCategory.CONFIGURATION, exc.code, False)
        # 准备 source_request，作为当前流程的中间状态或输出数据。
        source_request = self.definition.request
        # validator 对 active 来源已有同样保证；这里再次保护运行时对象被错误构造的情况。
        if source_request is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._failure(
                request,
                QuotaErrorCategory.CONFIGURATION,
                "quota_source_active_definition_incomplete",
                False,
            )
        # 需要鉴权时必须有凭据句柄，否则不能把请求发送到上游。
        if source_request.auth_scheme is not QuotaAuthScheme.NONE and request.target.credential_handle is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._failure(
                request,
                QuotaErrorCategory.CONFIGURATION,
                "quota_credential_handle_missing",
                False,
                credential_invalid=True,
            )
        # 调用 dict 获取 headers，供后续业务分支继续处理。
        headers = dict(source_request.headers)
        # 鉴权头只在运行时根据 auth_scheme 注入，配置中的普通 headers 不可覆盖其来源。
        if source_request.auth_scheme is QuotaAuthScheme.BEARER_API_KEY:
            # 鉴权头由运行时注入占位符，禁止配置侧直接写入敏感头
            headers["Authorization"] = "Bearer {{credential.api_key}}"
        # 根据 source_request.auth_scheme is QuotaAuthScheme.X_API_KEY 选择对应业务分支。
        elif source_request.auth_scheme is QuotaAuthScheme.X_API_KEY:
            # 准备 headers['X-Api-Key']，作为当前流程的中间状态或输出数据。
            headers["X-Api-Key"] = "{{credential.api_key}}"
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # transport 负责凭据解密、模板渲染、连接安全和响应体大小限制。
            response = await self._transport.send(
                QuotaTransportRequest(
                    operation=self.operation,
                    method=source_request.method,
                    url=source_request.url,
                    account_id=request.target.account_id,
                    external_account_id=request.target.external_account_id,
                    credential_handle=request.target.credential_handle,
                    timeout_ms=self.definition.timeout_ms,
                    max_response_bytes=self.definition.max_response_bytes,
                    header_templates=headers,
                    approved_ips=validated.approved_ips,
                )
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except QuotaTransportTimeoutError:
            # 超时通常可在退避后重试，保留 timeout 分类供调度策略使用。
            return self._failure(request, QuotaErrorCategory.TIMEOUT, "quota_upstream_timeout", True)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except QuotaTransportSecurityError:
            # SSRF/TLS 等安全拒绝不能重试，避免重复触发同一安全策略。
            return self._failure(
                request,
                QuotaErrorCategory.SECURITY,
                "quota_transport_security_rejected",
                False,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except QuotaTransportResponseTooLargeError:
            # 响应超过来源上限时请求本身不安全，记录专用协议错误且不重试。
            return self._failure(
                request,
                QuotaErrorCategory.RESPONSE_TOO_LARGE,
                "quota_upstream_response_too_large",
                False,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except QuotaTransportUnavailableError:
            # 上游不可用属于瞬态传输问题，允许调度退避后再次尝试。
            return self._failure(
                request,
                QuotaErrorCategory.TRANSPORT,
                "quota_upstream_unavailable",
                True,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except QuotaTransportError:
            # 其他已分类传输错误统一按可重试 transport failure 返回。
            return self._failure(request, QuotaErrorCategory.TRANSPORT, "quota_transport_failed", True)
        # 调用 max 获取 completed_at，供后续业务分支继续处理。
        completed_at = max(utc_datetime(self._clock(), "completed_at"), response.observed_at)
        # 调用 _payload_hash 获取 payload_hash，供后续业务分支继续处理。
        payload_hash = self._payload_hash(response.payload)
        # 只有 2xx 才进入 JSON 资源归一化；其他状态码统一进入 HTTP 失败分类。
        if 200 <= response.status_code < 300:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._normalize(request, validated, response, completed_at, payload_hash)
        # 非 2xx：映射为可分类的观测失败（含 429 retry-after）
        return self._http_failure(request, response, completed_at, payload_hash)

    # 业务意图：将 2xx JSON 按 mapping 归一为资源快照列表.
    def _normalize(
        self,
        request: QuotaFetchRequest,
        validated: ValidatedQuotaSource,
        response: QuotaTransportResponse,
        completed_at: datetime,
        payload_hash: str | None,
    ) -> QuotaObservationResult:
        """将 2xx JSON 按 mapping 归一为资源快照列表."""
        # 2xx 但没有 JSON 载荷仍是协议失败，不能生成空的成功观测。
        if response.payload is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._failure(
                request,
                QuotaErrorCategory.PROTOCOL,
                "quota_upstream_payload_missing",
                False,
                completed_at=completed_at,
                payload_hash=payload_hash,
            )
        # 准备 resources，作为当前流程的中间状态或输出数据。
        resources: list[QuotaWindowSnapshot] = []
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 预览与真实采集共用提取规则；缺失字段保持缺失，真实零值不被过滤。
            groups, missing_count = extract_response_fields(validated.mappings, response.payload)
            # 只有包含可观测字段的资源才构造快照。
            for key, values in groups.items():
                # 根据 not self._has_observed_resource(key, values) 选择对应业务分支。
                if not self._has_observed_resource(key, values):
                    # 该组没有足以证明资源存在的字段，跳过并继续处理其他资源。
                    continue
                # 调用 append 完成当前阶段的外部交互或状态处理。
                resources.append(
                    self._resource(
                        key,
                        values,
                        observed_at=response.observed_at,
                        mappings=tuple(item for item in validated.mappings if item.resource_key == key),
                    )
                )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (InvalidOperation, TypeError, ValueError) as exc:
            # 数值、布尔或时间字段无法解析时，整次响应按协议错误结束。
            return self._failure(
                request,
                QuotaErrorCategory.PROTOCOL,
                "quota_upstream_payload_invalid",
                False,
                completed_at=completed_at,
                payload_hash=payload_hash,
                details={"error_type": type(exc).__name__},
            )
        # 映射全部缺失或只有共享字段时没有可落库资源，不能返回成功/部分成功。
        if not resources:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._failure(
                request,
                QuotaErrorCategory.PROTOCOL,
                "quota_source_no_resources_mapped",
                False,
                completed_at=completed_at,
                payload_hash=payload_hash,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return QuotaObservationResult(
            account_id=request.target.account_id,
            source_code=self.source_code,
            source_version=self.source_version,
            status=(QuotaObservationStatus.PARTIAL if missing_count else QuotaObservationStatus.SUCCEEDED),
            # 任一 mapping 缺失即标 PARTIAL，但仍保留已解析出的资源
            resources=tuple(resources),
            observed_at=response.observed_at,
            completed_at=completed_at,
            payload_hash=payload_hash,
            metadata={"mapped_resource_count": len(resources), "missing_mapping_count": missing_count},
        )

    # 业务意图：判断字段组是否包含足以证明资源存在的业务观测字段。
    @staticmethod
    def _has_observed_resource(key: QuotaResourceKey, values: Mapping[str, Any]) -> bool:
        """判断字段组是否包含足以证明资源存在的业务观测字段。"""
        # 自定义上游统计字段也是有效观测，不要求同时返回额度百分比。
        if any(name == "request_count" or name == "window_start" or name.startswith("field_") for name in values):
            # 将 此分支约定的值 交还调用方，作为 _has_observed_resource 的处理结果
            return True
        # balance 只认数量字段；available 等共享元数据不足以单独生成余额资源。
        if key.window_type is QuotaWindowType.BALANCE:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return any(field in values for field in ("limit_value", "used_value", "remaining_value"))
        # 滚动窗口允许状态、数量、利用率或重置时间任一字段作为观测证据。
        return any(
            field in values
            for field in (
                "status",
                "limit_value",
                "used_value",
                "remaining_value",
                "utilization",
                "percent",
                "reset_at",
            )
        )

    def _resource(
        self,
        key: QuotaResourceKey,
        raw: Mapping[str, Any],
        *,
        observed_at: datetime,
        mappings: tuple[CompiledResourceMapping, ...] = (),
    ) -> QuotaWindowSnapshot:
        """保留上游字段，不推算剩余、已用、窗口起点或重置时刻。"""
        # 数值只做类型校验；缺失字段不会由其他字段补齐。
        limit_value = self._decimal(raw.get("limit_value"))
        # 经 self._decimal 取得 used_value，供 _resource 后续步骤使用
        used_value = self._decimal(raw.get("used_value"))
        # 经 self._decimal 取得 remaining_value，供 _resource 后续步骤使用
        remaining_value = self._decimal(raw.get("remaining_value"))
        # 经 self._decimal 取得 percent，供 _resource 后续步骤使用
        percent = self._decimal(raw.get("percent"))
        # 经 self._ratio 取得 utilization，供 _resource 后续步骤使用
        utilization = self._ratio(raw.get("utilization"))
        # 依据 percent 区分处理路径，保证 _resource 只执行适用分支
        if percent is not None:
            # 用 percent 守住此处前置约束，不满足合法路径时立即拒绝继续
            if percent < 0:
                # 终止 _resource 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("percent must be non-negative")
            # percent 明确表示百分数；内部调度使用比例，展示仍读取 reported_percent 原值。
            utilization = min(percent, Decimal("100")) / Decimal("100")
        # 用 any、value、limit_value、used_value、remaining_value 守住此处前置约束，不满足合法路径时立即拒绝继续
        if any(value is not None and value < 0 for value in (limit_value, used_value, remaining_value)):
            # 终止 _resource 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("negative quota resource value")
        # 余额资源编码由配置显式指定；窗口单位未返回时不猜测货币或请求数。
        quantitative = any(value is not None for value in (limit_value, used_value, remaining_value))
        # 保存 unit 的阶段状态，供 _resource 后续判断与输出复用
        unit = str(raw["unit"]).strip() if raw.get("unit") is not None else None
        # 单位可由企业映射显式声明；只有未声明时才读取余额资源编码。
        configured_units = {
            item.unit
            for item in mappings
            if item.field_name in {"limit_value", "used_value", "remaining_value"} and item.unit
        }
        # 用 len、configured_units 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(configured_units) > 1:
            # 终止 _resource 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("quota quantities have incompatible configured units")
        # 依据 quantitative、configured_units、unit 区分处理路径，保证 _resource 只执行适用分支
        if quantitative and not unit and configured_units:
            # 经 next 取得 unit，供 _resource 后续步骤使用
            unit = next(iter(configured_units))
        # 依据 quantitative、unit、key.window_type、QuotaWindowType.BALANCE 区分处理路径，保证 _resource 只执行适用分支
        if quantitative and not unit and key.window_type is QuotaWindowType.BALANCE:
            # 保存 unit 的阶段状态，供 _resource 后续判断与输出复用
            unit = key.native_resource_code
        # 依据 quantitative 区分处理路径，保证 _resource 只执行适用分支
        if not quantitative:
            # 保存 unit 的阶段状态，供 _resource 后续判断与输出复用
            unit = None
        # 经 self._boolean 取得 available，供 _resource 后续步骤使用
        available = self._boolean(raw.get("available"))
        # 经 self._status 取得 status，供 _resource 后续步骤使用
        status = self._status(raw.get("status"), available, utilization, remaining_value)
        # 每个配置字段独立保存原值和显示元数据，不保存未配置的响应内容或认证信息。
        attributes = reported_field_attributes(raw, mappings)
        # 依据 available 区分处理路径，保证 _resource 只执行适用分支
        if available is not None:
            # 保存 attributes['available'] 的阶段状态，供 _resource 后续判断与输出复用
            attributes["available"] = available
        # 逐轮处理 此处限定的输入，使 _resource 按声明的范围推进
        for name in ("granted_value", "topped_up_value"):
            # 依据 name、raw 区分处理路径，保证 _resource 只执行适用分支
            if name in raw:
                # 经 self._decimal 取得 attributes[name]，供 _resource 后续步骤使用
                attributes[name] = self._decimal(raw[name])
        # 上游重置时刻即使已过去也原样保留；新鲜度只决定是否需要再次查询。
        reset_at = self._datetime(raw.get("reset_at"))
        # 经 any 取得 partial，供 _resource 后续步骤使用
        partial = any(item.field_name not in raw or raw[item.field_name] is None for item in mappings)
        # 将 QuotaWindowSnapshot、key.window_type、key.native_resour… 交还调用方，作为 _resource 的处理结果
        return QuotaWindowSnapshot(
            window_type=key.window_type,
            native_resource_code=key.native_resource_code,
            status=status,
            limit_value=limit_value,
            used_value=used_value,
            remaining_value=remaining_value,
            utilization=utilization,
            unit=unit,
            reset_at=reset_at,
            observed_at=observed_at,
            stale_at=observed_at + timedelta(seconds=self.definition.poll_policy.freshness_seconds),
            source=QuotaObservationSource.ACTIVE_HTTP,
            quality=QuotaDataQuality.PARTIAL if partial else QuotaDataQuality.EXACT,
            attributes=attributes,
        )

    # 业务意图：从原始 status 或 available/utilization/remaining 推导窗口状态.
    @staticmethod
    def _status(
        raw: object,
        available: bool | None,
        utilization: Decimal | None,
        remaining: Decimal | None,
    ) -> QuotaWindowStatus:
        """从原始 status 或 available/utilization/remaining 推导窗口状态.

        utilization >= 0.8 视为 WARNING；>=1 或 remaining==0 视为 EXHAUSTED。
        """
        # 上游显式 status 优先，保持供应商对特殊状态的定义。
        if raw is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            # 仅把明确的上游状态映射为调度状态；显示层始终保留原始状态文本。
            aliases = {"ok": "available", "rate-limited": "exhausted", "unavailable": "exhausted"}
            # 经 str(…).strip(…).lower 取得 value，供 _status 后续步骤使用
            value = str(raw).strip().lower()
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将 QuotaWindowStatus、aliases.get、value 交还调用方，作为 _status 的处理结果
                return QuotaWindowStatus(aliases.get(value, value))
            # 捕获此处列出的异常，按该分支的规则处理失败
            except ValueError:
                # 将 QuotaWindowStatus.UNKNOWN 交还调用方，作为 _status 的处理结果
                return QuotaWindowStatus.UNKNOWN
        # 明确不可用、用量耗尽或利用率达到 100% 时归为耗尽。
        if available is False or remaining == 0 or (utilization is not None and utilization >= 1):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return QuotaWindowStatus.EXHAUSTED
        # 尚未耗尽但利用率达到告警阈值时归为 warning。
        if utilization is not None and utilization >= Decimal("0.8"):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return QuotaWindowStatus.WARNING
        # 有任一可用性/数量/利用率证据但未触发上面条件时归为 available。
        if available is True or remaining is not None or utilization is not None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return QuotaWindowStatus.AVAILABLE
        # 没有任何状态证据时保留 unknown，避免无依据地宣称可用。
        return QuotaWindowStatus.UNKNOWN

    # 业务意图：解析有限 Decimal；拒绝 bool.
    @staticmethod
    def _decimal(value: object) -> Decimal | None:
        """解析有限 Decimal；拒绝 bool."""
        # 缺失值保持 None，由上层决定是否构成部分观测。
        if value is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # bool 虽是 int 子类，但不能被当作额度数值。
        if isinstance(value, bool):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("boolean is not a decimal")
        # 调用 Decimal 获取 result，供后续业务分支继续处理。
        result = Decimal(str(value).strip())
        # 无穷大/NaN 无法参与额度计算，统一拒绝。
        if not result.is_finite():
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("decimal must be finite")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 业务意图：解析占比；(1,100] 视为百分比并除以 100.
    @classmethod
    def _ratio(cls, value: object) -> Decimal | None:
        """解析明确的 0~1 比例；百分数字段必须显式映射为 percent。"""
        # 调用 _decimal 获取 result，供后续业务分支继续处理。
        result = cls._decimal(value)
        # 未提供占比时不制造默认值，交由其他字段推导或保持未知。
        if result is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 归一化后必须位于 [0, 1]，否则说明上游比例非法。
        if not Decimal("0") <= result <= Decimal("1"):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("utilization is outside zero and one")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 业务意图：解析布尔；支持 available/unavailable 等同义词.
    @staticmethod
    def _boolean(value: object) -> bool | None:
        """解析布尔；支持 available/unavailable 等同义词."""
        # 缺失布尔值保持未知，不擅自判断可用性。
        if value is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 原生 bool 直接复用，避免把 False 转成字符串后误判。
        if isinstance(value, bool):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return value
        # 调用 lower 获取 normalized，供后续业务分支继续处理。
        normalized = str(value).strip().lower()
        # 收敛常见真值文本和数值文本为 True。
        if normalized in {"1", "true", "yes", "available"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True
        # 收敛常见假值文本和数值文本为 False。
        if normalized in {"0", "false", "no", "unavailable"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return False
        # 未登记的文本不能安全推断，抛错让整次响应归类为协议失败。
        raise ValueError("boolean value is invalid")

    # 业务意图：解析 reset_at：datetime/时间戳/ISO8601.
    @staticmethod
    def _datetime(value: object) -> datetime | None:
        """解析 reset_at：datetime/时间戳/ISO8601."""
        # 缺失重置时间保持 None，由新鲜度窗口决定 stale_at。
        if value is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 已是 datetime 时只做 UTC 规范化。
        if isinstance(value, datetime):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return utc_datetime(value, "reset_at")
        # 数字按 Unix 时间戳解释；排除 bool，避免把 True 当成 1 秒。
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return datetime.fromtimestamp(float(value), tz=UTC)
        # 其他值按 ISO8601 解析，Z 先替换为 Python 接受的 UTC 偏移写法。
        text = str(value).strip().replace("Z", "+00:00")
        # 调用 fromisoformat 获取 parsed，供后续业务分支继续处理。
        parsed = datetime.fromisoformat(text)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return utc_datetime(parsed, "reset_at")

    # 业务意图：将非 2xx HTTP 状态映射为分类 failure（429/401/403/5xx）.
    def _http_failure(
        self,
        request: QuotaFetchRequest,
        response: QuotaTransportResponse,
        completed_at: datetime,
        payload_hash: str | None,
    ) -> QuotaObservationResult:
        """将非 2xx HTTP 状态映射为分类 failure（429/401/403/5xx）."""
        # 429 表示限流：返回专用状态，并尽量使用 Retry-After 计算下次时间。
        if response.status_code == 429:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._failure(
                request,
                QuotaErrorCategory.RATE_LIMITED,
                "quota_upstream_rate_limited",
                True,
                completed_at=completed_at,
                payload_hash=payload_hash,
                status=QuotaObservationStatus.RATE_LIMITED,
                retry_at=self._retry_at(response.headers.get("retry-after"), response.observed_at),
            )
        # 401 是鉴权失败，403 是权限失败；两者都标记凭据不可用且不自动重试。
        if response.status_code in {401, 403}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self._failure(
                request,
                QuotaErrorCategory.AUTHENTICATION if response.status_code == 401 else QuotaErrorCategory.AUTHORIZATION,
                "quota_upstream_credential_rejected",
                False,
                credential_invalid=True,
                completed_at=completed_at,
                payload_hash=payload_hash,
            )
        # 5xx 通常是上游瞬时故障，允许重试；其余非 2xx 按协议状态错误结束。
        if 500 <= response.status_code < 600:
            # 准备 category，作为当前流程的中间状态或输出数据。
            category = QuotaErrorCategory.UPSTREAM_SERVER
            # 准备 code，作为当前流程的中间状态或输出数据。
            code = "quota_upstream_server_error"
            # 准备 retryable，作为当前流程的中间状态或输出数据。
            retryable = True
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 准备 category，作为当前流程的中间状态或输出数据。
            category = QuotaErrorCategory.PROTOCOL
            # 准备 code，作为当前流程的中间状态或输出数据。
            code = "quota_upstream_http_status_invalid"
            # 准备 retryable，作为当前流程的中间状态或输出数据。
            retryable = False
        # 使用上面选出的分类/错误码构造无资源失败结果。
        return self._failure(
            request,
            category,
            code,
            retryable,
            completed_at=completed_at,
            payload_hash=payload_hash,
        )

    # 业务意图：构造无资源的失败观测结果.
    def _failure(
        self,
        request: QuotaFetchRequest,
        category: QuotaErrorCategory,
        code: str,
        retryable: bool,
        *,
        credential_invalid: bool = False,
        completed_at: datetime | None = None,
        payload_hash: str | None = None,
        status: QuotaObservationStatus | None = None,
        retry_at: datetime | None = None,
        details: Mapping[str, str | int | bool | Decimal | None] | None = None,
    ) -> QuotaObservationResult:
        """构造无资源的失败观测结果."""
        # completed_at 至少是当前时钟，observed_at 不晚于请求发起时间，保持时间单调约束。
        completed = utc_datetime(completed_at or self._clock(), "completed_at")
        # 调用 min 获取 observed，供后续业务分支继续处理。
        observed = min(completed, request.requested_at)
        # 显式 status 优先；否则只有凭据无效时使用专用状态，其余统一为 FAILED。
        return QuotaObservationResult(
            account_id=request.target.account_id,
            source_code=self.source_code,
            source_version=self.source_version,
            status=status
            or (QuotaObservationStatus.CREDENTIAL_INVALID if credential_invalid else QuotaObservationStatus.FAILED),
            resources=(),
            observed_at=observed,
            completed_at=completed,
            payload_hash=payload_hash,
            failure=QuotaFailure(category, code, retryable, retry_at=retry_at, details=details or {}),
        )

    # 业务意图：对 JSON 载荷做稳定 SHA-256；不可序列化则返回 None.
    @staticmethod
    def _payload_hash(payload: Mapping[str, Any] | None) -> str | None:
        """对 JSON 载荷做稳定 SHA-256；不可序列化则返回 None."""
        # 没有载荷时没有可计算的内容摘要。
        if payload is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 排序键和固定分隔符保证同一 JSON 内容得到稳定摘要。
            raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except (TypeError, ValueError):
            # 载荷含不可 JSON 序列化对象时放弃摘要，不影响失败结果返回。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return hashlib.sha256(raw).hexdigest()

    # 业务意图：解析 Retry-After：秒数或 HTTP-date.
    @staticmethod
    def _retry_at(value: str | None, observed_at: datetime) -> datetime | None:
        """解析 Retry-After：秒数或 HTTP-date."""
        # 没有 Retry-After 时不额外约束调度器的 retry 时间。
        if value is None:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 纯整数按相对秒数处理，并截断负数为立即可重试。
            seconds = int(value)
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except ValueError:
            # 非整数尝试按 HTTP-date 解析，兼容 RFC 7231 的日期格式。
            try:
                # 调用 parsedate_to_datetime 获取 parsed，供后续业务分支继续处理。
                parsed = parsedate_to_datetime(value)
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return utc_datetime(parsed, "retry_at")
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError, OverflowError):
                # 日期也无法解析时忽略该头，交由常规退避策略决定。
                return None
        # 相对秒数从上游观测时间起算，避免使用本地当前时间造成漂移。
        return observed_at + timedelta(seconds=max(0, seconds))


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ActiveHttpQuotaSource",
    "ActiveHttpRequestDefinition",
    "CompiledResourceMapping",
    "QuotaSourceConfigurationError",
    "QuotaSourceDefinition",
    "QuotaSourceValidator",
    "RestrictedJsonPath",
    "SourcePollPolicy",
    "ValidatedQuotaSource",
    # Public extraction is shared by query execution and configuration preview.
    "extract_response_fields",
    "reported_field_attributes",
]
