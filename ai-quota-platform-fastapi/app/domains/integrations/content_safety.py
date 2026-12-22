"""Content-safety policy evaluation at the accounting gateway boundary.

网关边界的内容安全评估。入站在 admission 拦截，出站在非流式响应后或流式聚合后校验；block 抛 ContentSafetyRejectedError，由网关转 400。
"""

# 模块说明：实现 content_safety 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 同步 DNS 校验交给共享工作线程，避免阻塞网关事件循环。
import asyncio

# 评估结果仅携带请求内的有界派生前缀，不改变业务表示或相等比较。
from dataclasses import dataclass, field

# 装配 hashlib 依赖，使 content_safety 使用标准接口完成其职责
import hashlib

# 装配 ipaddress 依赖，使 content_safety 使用标准接口完成其职责
import ipaddress

# 装配 json 依赖，使 content_safety 使用标准接口完成其职责
import json

# 装配 re 依赖，使 content_safety 使用标准接口完成其职责
import re

# 装配 socket 依赖，使 content_safety 使用标准接口完成其职责
import socket

# 装配 time 依赖，使 content_safety 使用标准接口完成其职责
import time

# 装配 SimpleNamespace 依赖，使 content_safety 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 content_safety 使用标准接口完成其职责
from typing import Any

# 装配 urlparse 依赖，使 content_safety 使用标准接口完成其职责
from urllib.parse import urlparse

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection

# 复用共享边界 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ContentSafetyProviderConfig

# 复用共享边界 app.domains.configuration.secrets，避免在本模块复制其规则
from app.domains.configuration.secrets import read_configuration_secret

# 复用共享边界 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity, review_usage

# 解析复用只属于本次前置脱敏；规则查询与后续检测仍保留各自执行边界。
from app.domains.integrations.content_masking import MaskingArgumentCache, compile_masking_rule, mask_input

# 复用共享边界 app.domains.integrations.content_review_admission，避免在本模块复制其规则
from app.domains.integrations.content_review_admission import review_dispatch_capacity

# 复用共享边界 app.domains.integrations.content_safety_actions，避免在本模块复制其规则
from app.domains.integrations.content_safety_actions import CONTENT_ACTIONS, merge_content_action, resolve_rule_action

# Reuse only CEL parse trees; tenant rule selection and per-request evaluation stay in this module.
from app.domains.integrations.content_safety_cel import compile_cel_expression

# 复用共享边界 app.domains.integrations.content_safety_coverage，避免在本模块复制其规则
from app.domains.integrations.content_safety_coverage import (
    EVENT_TYPES,
    DetectionCoverage,
    disabled_reason,
    output_validation_available,
)

# 复用共享边界 app.domains.integrations.content_safety_evidence，避免在本模块复制其规则
from app.domains.integrations.content_safety_evidence import DetectionEvidence

# 复用共享边界 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent

# 复用共享边界 app.domains.platform.models.cel_rule，避免在本模块复制其规则
from app.domains.platform.models.cel_rule import CelRule

# 复用共享边界 app.domains.platform.models.content_detection_rule，避免在本模块复制其规则
from app.domains.platform.models.content_detection_rule import ContentDetectionRule

# 复用共享边界 app.domains.platform.models.content_safety_policy，避免在本模块复制其规则
from app.domains.platform.models.content_safety_policy import DEFAULT_MAX_CONTENT_CHARS, ContentSafetyPolicy

# 复用共享边界 app.domains.platform.models.masking_rule，避免在本模块复制其规则
from app.domains.platform.models.masking_rule import MaskingRule

# 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import resolve_collection_candidates, validate_frozen_collection_candidate

# 复用共享边界 app.domains.supply.local_inference_service，避免在本模块复制其规则
from app.domains.supply.local_inference_service import adapter_for_account

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountPool, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# Borrow only the worker-owned transport; credentials, timeouts and decisions remain request-local.
from app.utils.content_safety_client import get_content_safety_client

# 复用共享边界 app.utils.inference_parameters，避免在本模块复制其规则
from app.utils.inference_parameters import validate_inference_parameters


# 准备 CONTENT_SAFETY_SOURCES，作为当前流程的中间状态或输出数据。
CONTENT_SAFETY_SOURCES = ("mask", "regex", "cel", "cloud", "local_llm")
# 准备 RULE_CONFIG_FIELDS，作为当前流程的中间状态或输出数据。
RULE_CONFIG_FIELDS = {
    "mask": ("name", "rule_type", "pattern", "replacement", "mask_mode", "priority", "is_active"),
    "regex": (
        "name",
        "description",
        "rule_type",
        "pattern",
        "scope",
        "action",
        "replacement",
        "category",
        "severity",
        "priority",
        "enabled",
    ),
    "cel": ("name", "description", "expression", "scope", "action", "severity", "priority", "enabled"),
}


# 业务意图：固定检测时的规则身份与配置指纹，不把表达式、替换内容或正文写入公开快照。
def _rule_snapshot(
    rule: Any,
    source: str,
    policy: Any,
    *,
    failed: bool = False,
    effective_action: str,
    action_source: str | None = None,
) -> dict[str, Any]:
    """固定检测时的规则身份与配置指纹，不把表达式、替换内容或正文写入公开快照。"""
    # 准备 configuration，作为当前流程的中间状态或输出数据。
    configuration = {field: getattr(rule, field, None) for field in RULE_CONFIG_FIELDS[source]}
    # 调用 dumps 获取 encoded，供后续业务分支继续处理。
    encoded = json.dumps(configuration, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    # 准备 configured，作为当前流程的中间状态或输出数据。
    configured = "mask" if source == "mask" else rule.action
    # 准备 inherited，作为当前流程的中间状态或输出数据。
    inherited = configured == "inherit"
    # 准备 default_action，作为当前流程的中间状态或输出数据。
    default_action = getattr(policy, "default_action", None) if inherited else None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "source": source,
        "rule_id": rule.id,
        "name": getattr(rule, "name", None),
        "action": configured,
        "effective_action": effective_action,
        "action_source": action_source or ("policy_default" if inherited else "rule"),
        "policy_default_action": default_action if default_action in CONTENT_ACTIONS else None,
        "severity": getattr(rule, "severity", None),
        "config_hash": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
        "policy_version": getattr(policy, "active_version", None),
        "outcome": "error" if failed else "match",
    }


# 业务意图：策略判定阻断时抛出，reason_code 会回传给网关。
class ContentSafetyRejectedError(RuntimeError):
    """策略判定阻断时抛出，reason_code 会回传给网关。"""

    # 业务意图：保存原因与安全长度信息，超限映射 HTTP 413，其余阻断映射 400。
    def __init__(self, reason_code: str, *, details: dict[str, int] | None = None) -> None:
        """保存原因与安全长度信息，超限映射 HTTP 413，其余阻断映射 400。"""

        # 准备 self.reason_code，作为当前流程的中间状态或输出数据。
        self.reason_code = reason_code
        # 准备 self.status_code，作为当前流程的中间状态或输出数据。
        self.status_code = 413 if reason_code == "CONTENT_INPUT_TOO_LARGE" else 400
        # 准备 self.details，作为当前流程的中间状态或输出数据。
        self.details = details
        # 调用 __init__ 完成当前阶段的外部交互或状态处理。
        super().__init__(reason_code)


# 业务意图：单次评估结果，含改写后的内容、动作和匹配路径。
@dataclass(frozen=True)
class ContentSafetyEvaluation:
    """单次评估结果，含改写后的内容、动作和匹配路径。"""

    # 准备 output，作为当前流程的中间状态或输出数据。
    output: Any
    # 准备 action，作为当前流程的中间状态或输出数据。
    action: str
    # 准备 severity，作为当前流程的中间状态或输出数据。
    severity: str | None
    # 准备 matched_paths，作为当前流程的中间状态或输出数据。
    matched_paths: list[str]
    # 准备 content_hash，作为当前流程的中间状态或输出数据。
    content_hash: str | None
    # 准备 latency_ms，作为当前流程的中间状态或输出数据。
    latency_ms: int
    # 准备 enabled，作为当前流程的中间状态或输出数据。
    enabled: bool = True
    # 准备 provider，作为当前流程的中间状态或输出数据。
    provider: str | None = None
    # 准备 error_code，作为当前流程的中间状态或输出数据。
    error_code: str | None = None
    # 准备 sources，作为当前流程的中间状态或输出数据。
    sources: tuple[str, ...] = ()
    # 准备 matched_rules，作为当前流程的中间状态或输出数据。
    matched_rules: tuple[dict[str, Any], ...] = ()
    # 准备 llm_sensitive，作为当前流程的中间状态或输出数据。
    llm_sensitive: bool | None = None
    # 准备 llm_response_json，作为当前流程的中间状态或输出数据。
    llm_response_json: dict[str, Any] | None = None
    # 准备 provider_response_json，作为当前流程的中间状态或输出数据。
    provider_response_json: dict[str, Any] | None = None
    # 准备 error_message，作为当前流程的中间状态或输出数据。
    error_message: str | None = None
    # 准备 coverage，作为当前流程的中间状态或输出数据。
    coverage: dict[str, Any] | None = None
    # 命中时只保留最终序列化文本的前512字符，避免审计重新编码完整正文。
    _audit_excerpt: str | None = field(default=None, repr=False, compare=False, kw_only=True)

    # 业务意图：仅明确的本地阻断规则或唯一命中规则可作为主规则，服务判定不借用规则 ID。
    @property
    def primary_rule(self) -> dict[str, Any] | None:
        """仅明确的本地阻断规则或唯一命中规则可作为主规则，服务判定不借用规则 ID。"""
        # 根据 self.error_code in {'CONTENT_INPUT_TOO_LARGE', 'CONTENT_MAX_CHARS_INVALID'} 选择对应业务分支。
        if self.error_code in {"CONTENT_INPUT_TOO_LARGE", "CONTENT_MAX_CHARS_INVALID"}:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 根据 not self.matched_rules or any((source in self.sources for source in ('cloud', 'lo… 选择对应业务分支。
        if not self.matched_rules or any(source in self.sources for source in ("cloud", "local_llm")):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 根据 self.action == 'block' 选择对应业务分支。
        if self.action == "block":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.matched_rules[-1]
        # 根据 len(self.matched_rules) == 1 and self.sources == (self.matched_rules[0]['source']… 选择对应业务分支。
        if len(self.matched_rules) == 1 and self.sources == (self.matched_rules[0]["source"],):
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.matched_rules[0]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：按实际命中/错误来源归类，多个来源保留为 mixed。
    @property
    def tier(self) -> str:
        """按实际命中/错误来源归类，多个来源保留为 mixed。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.sources[0] if len(self.sources) == 1 else ("mixed" if self.sources else "unknown")

    # 业务意图：block 视为 rejected，其余视为 allowed。
    @property
    def decision(self) -> str:
        """block 视为 rejected，其余视为 allowed。"""

        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "rejected" if self.action == "block" else "allowed"


# 业务意图：Return whether a stream must be held until output validation succeeds.
async def stream_output_validation_enabled(
    session: Any, *, enterprise_id: int, audit_context: dict[str, Any] | None = None
) -> bool:
    """Return whether a stream must be held until output validation succeeds.

    为 True 时流式响应必须攒齐后再做输出校验，不能边推边放行。
    """

    # 依据 output_validation_available 区分处理路径，保证 stream_output_validation_enabled 只执行适用分支
    if not output_validation_available():
        # 依据 audit_context 区分处理路径，保证 stream_output_validation_enabled 只执行适用分支
        if audit_context is not None:
            # 等待 record_output_validation_deferred 完成 stream_output_validation_enabled 此阶段的边界操作
            await record_output_validation_deferred(enterprise_id=enterprise_id, audit_context=audit_context)
        # 将 此分支约定的值 交还调用方，作为 stream_output_validation_enabled 的处理结果
        return False
    # Only available capabilities need a tenant policy query.
    policy = await _content_policy(session, enterprise_id)
    # 调用 disabled_reason 获取 reason，供后续业务分支继续处理。
    reason = disabled_reason(policy, "output")
    # 根据 reason and audit_context is not None 选择对应业务分支。
    if reason and audit_context is not None:
        # 调用 _write_content_event 完成当前阶段的外部交互或状态处理。
        await _write_content_event(
            result=_skipped_evaluation(policy, reason),
            enterprise_id=enterprise_id,
            stage="output",
            **audit_context,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return reason is None


# 业务意图：读取未删除策略，包括关闭状态，以便记录准确的跳过原因。
async def _content_policy(session: Any, enterprise_id: int) -> Any:
    """读取未删除策略，包括关闭状态，以便记录准确的跳过原因。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return await session.scalar(
        select(ContentSafetyPolicy).where(
            ContentSafetyPolicy.enterprise_id == enterprise_id,
            ContentSafetyPolicy.deleted_at.is_(None),
        )
    )


# 业务意图：流式直通或未完成聚合时只保留状态，不伪造正文及其 hash。
def _skipped_evaluation(policy: Any, reason: str) -> ContentSafetyEvaluation:
    """流式直通或未完成聚合时只保留状态，不伪造正文及其 hash。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ContentSafetyEvaluation(
        output=None,
        action="block" if reason == "stream_too_large" else "log" if reason == "stream_interrupted" else "allow",
        severity=None,
        matched_paths=[],
        content_hash=None,
        latency_ms=0,
        enabled=False,
        coverage=DetectionCoverage(policy, "output").snapshot(reason=reason),
    )


# 业务意图：记录已进入缓冲但未能执行检测的流式输出；事务由网关提交。
async def record_stream_validation_skip(
    session: Any, *, enterprise_id: int, reason: str, audit_context: dict[str, Any]
) -> None:
    """记录已进入缓冲但未能执行检测的流式输出；事务由网关提交。"""
    # 调用 _content_policy 获取 policy，供后续业务分支继续处理。
    policy = await _content_policy(session, enterprise_id)
    # 调用 _write_content_event 完成当前阶段的外部交互或状态处理。
    await _write_content_event(
        result=_skipped_evaluation(policy, reason),
        enterprise_id=enterprise_id,
        stage="output",
        **audit_context,
    )


async def record_output_validation_deferred(*, enterprise_id: int, audit_context: dict[str, Any]) -> None:
    """Persist the release capability skip without opening a business DB session."""
    # 等待 _write_content_event 完成 record_output_validation_deferred 此阶段的边界操作
    await _write_content_event(
        result=_skipped_evaluation(None, "output_validation_deferred"),
        enterprise_id=enterprise_id,
        stage="output",
        **audit_context,
    )


# 业务意图：序列化完整内容；检测与指纹计算都不得静默丢弃尾部。
def _serialized(value: Any) -> str:
    """序列化完整内容；检测与指纹计算都不得静默丢弃尾部。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# 业务意图：限制策略为 1 至 100 万字符的整数，拒绝布尔值、隐式转换和无界检测。
def validate_content_limit(value: Any) -> int:
    """限制策略为 1 至 100 万字符的整数，拒绝布尔值、隐式转换和无界检测。"""
    # 根据 type(value) is not int or not 1 <= value <= DEFAULT_MAX_CONTENT_CHARS 选择对应业务分支。
    if type(value) is not int or not 1 <= value <= DEFAULT_MAX_CONTENT_CHARS:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("CONTENT_MAX_CHARS_INVALID")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：keyword 规则按字面量转义，regex 规则直接编译。
def _compiled(rule) -> re.Pattern[str]:
    """keyword 规则按字面量转义，regex 规则直接编译。"""

    # 根据 getattr(rule, 'rule_type', 'regex') == 'keyword' 选择对应业务分支。
    if getattr(rule, "rule_type", "regex") == "keyword":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return re.compile(re.escape(rule.pattern), re.IGNORECASE)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return re.compile(rule.pattern, re.IGNORECASE)


# 业务意图：云厂商检测端点白名单。
def _allowed_provider_hosts() -> set[str]:
    """云厂商检测端点白名单。"""

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        host.strip().lower().rstrip(".") for host in settings.CONTENT_SAFETY_ALLOWED_HOSTS.split(",") if host.strip()
    }


# 业务意图：只允许 https、无用户信息、主机在白名单且非私网。
def _validate_provider_endpoint(value: Any) -> str:
    """只允许 https、无用户信息、主机在白名单且非私网。"""

    # 根据 not isinstance(value, str) 选择对应业务分支。
    if not isinstance(value, str):
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("content_provider_endpoint_invalid")
    # 调用 urlparse 获取 parsed，供后续业务分支继续处理。
    parsed = urlparse(value)
    # 禁止 http、内嵌凭据和私网地址，降低 SSRF 面。
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("content_provider_endpoint_invalid")
    # 调用 rstrip 获取 host，供后续业务分支继续处理。
    host = parsed.hostname.lower().rstrip(".")
    # 根据 host not in _allowed_provider_hosts() 选择对应业务分支。
    if host not in _allowed_provider_hosts():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("content_provider_host_not_allowed")
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 getaddrinfo 获取 addresses，供后续业务分支继续处理。
        addresses = socket.getaddrinfo(host, None, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except socket.gaierror:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("content_provider_host_unresolvable") from None
    # 根据 not settings.CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS 选择对应业务分支。
    if not settings.CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS:
        # 遍历 addresses，逐项执行当前集合的处理逻辑。
        for _, _, _, _, sockaddr in addresses:
            # 调用 ip_address 获取 address，供后续业务分支继续处理。
            address = ipaddress.ip_address(sockaddr[0])
            # 根据 address.is_private or address.is_loopback or address.is_link_local or address.is_… 选择对应业务分支。
            if (
                address.is_private
                or address.is_loopback
                or address.is_link_local
                or address.is_multicast
                or address.is_reserved
                or address.is_unspecified
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("content_provider_host_unsafe")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value


# 业务意图：将一次服务失败转换为内部结果；失败策略按实际来源选择。
def _provider_error(policy: ContentSafetyPolicy, source: str, exc: Exception) -> dict[str, Any]:
    """将一次服务失败转换为内部结果；失败策略按实际来源选择。"""
    # 准备 invalid_mask，作为当前流程的中间状态或输出数据。
    invalid_mask = str(exc) == "CONTENT_PROVIDER_MASK_UNSUPPORTED"
    # 准备 failure_mode，作为当前流程的中间状态或输出数据。
    failure_mode = policy.cloud_failure_mode if source == "cloud" else policy.llm_failure_mode
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "decision": "error",
        "error_code": "CONTENT_PROVIDER_MASK_UNSUPPORTED" if invalid_mask else "content_provider_unavailable",
        "failure_mode": "block" if invalid_mask else failure_mode,
    }


# 业务意图：失败即拒绝独立于组合策略；OR 的成功阻断也可立即结束检测。
def _provider_rejects_immediately(decision: dict[str, Any], strategy: str) -> bool:
    """失败即拒绝独立于组合策略；OR 的成功阻断也可立即结束检测。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return (decision["decision"] == "error" and decision["failure_mode"] == "block") or (
        strategy != "and" and decision["decision"] == "block"
    )


# 业务意图：调用已选定的单个服务；自动检测先筛选，显式诊断可直接探测停用服务。
async def _provider_decision(
    session: Any,
    *,
    config: ContentSafetyProviderConfig,
    policy: ContentSafetyPolicy,
    enterprise_id: int,
    stage: str,
    text: str,
    model: str,
    protocol: str,
    evidence: DetectionEvidence | None = None,
    resolve_saved_credential: bool = False,
) -> dict[str, Any]:
    """调用已选定的单个服务；自动检测先筛选，显式诊断可直接探测停用服务。"""
    # 准备 audit，作为当前流程的中间状态或输出数据。
    audit = evidence if evidence is not None else DetectionEvidence()
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with audit.capture(
            "cloud", policy, {"provider_id": config.id, "provider": getattr(config, "provider", None)}
        ) as attempt:
            # 准备 public，作为当前流程的中间状态或输出数据。
            public = config.public_config or {}
            # 只在线程中执行端点校验；逐次解析且通过后才在当前协程读取凭据、发送 HTTP。
            endpoint = await asyncio.to_thread(_validate_provider_endpoint, public.get("endpoint"))
            # 准备 headers，作为当前流程的中间状态或输出数据。
            headers = {"Content-Type": "application/json"}
            # 准备 credential_id，作为当前流程的中间状态或输出数据。
            credential_id = config.credential_id
            # 根据 resolve_saved_credential 选择对应业务分支。
            if resolve_saved_credential:
                # 预览只信任企业内同名服务的当前绑定，不信任快照中的 ID。
                # 与发布 _sync_providers 一致：恢复同名软删除项时也保留该绑定。
                credential_id = (
                    await session.execute(
                        select(ContentSafetyProviderConfig.credential_id).where(
                            ContentSafetyProviderConfig.enterprise_id == enterprise_id,
                            ContentSafetyProviderConfig.provider == str(config.provider or "").strip(),
                        )
                    )
                ).scalar_one_or_none()
            # 根据 credential_id is not None 选择对应业务分支。
            if credential_id is not None:
                # 调用 read_configuration_secret 获取 api_key，供后续业务分支继续处理。
                api_key = await read_configuration_secret(
                    session,
                    enterprise_id=enterprise_id,
                    credential_id=credential_id,
                    domain="content_safety",
                    purpose="api_key",
                )
                # 准备 headers['Authorization']，作为当前流程的中间状态或输出数据。
                headers["Authorization"] = f"Bearer {api_key}"
            # 调用 use_headers 完成当前阶段的外部交互或状态处理。
            attempt.use_headers(headers)
            # 调用 get 获取 timeout_ms，供后续业务分支继续处理。
            timeout_ms = public.get("timeout_ms", policy.llm_timeout_ms)
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 max 获取 timeout_seconds，供后续业务分支继续处理。
                timeout_seconds = max(0.1, min(120.0, int(timeout_ms) / 1000))
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("content_provider_timeout_invalid") from None
            # 仅借用连接池；身份与四类超时逐次传入，不修改共享默认状态。
            client = get_content_safety_client()
            # 异步调用完成后保留 response，供 _provider_decision 后续步骤使用
            response = await client.post(
                endpoint,
                headers=headers,
                timeout=httpx.Timeout(timeout_seconds),
                json={
                    "stage": stage,
                    "content": text,
                    "model": model,
                    "protocol": protocol,
                    "system_prompt": policy.system_prompt,
                    "review_prompt": policy.review_prompt,
                },
            )
            # post 已完整读取并关闭响应流，保留池供下次请求复用；错误响应仍先记录证据。
            attempt.http_status = response.status_code
            # Successful JSON evidence needs no separate full-body text decoding; errors retain original text.
            try:
                # 调用 response.raise_for_status 完成 _provider_decision 此阶段的边界操作
                response.raise_for_status()
                # 经 response.json 取得 result，供 _provider_decision 后续步骤使用
                result = response.json()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except Exception:
                # 保存 attempt.response 的阶段状态，供 _provider_decision 后续判断与输出复用
                attempt.response = response.text
                # 终止 _provider_decision 此条失败路径，将异常交给调用方决定后续处理
                raise
            # 保存 attempt.response 的阶段状态，供 _provider_decision 后续判断与输出复用
            attempt.response = result if result is not None else response.text
            # 根据 isinstance(result, dict) and result.get('decision') == 'mask' 选择对应业务分支。
            if isinstance(result, dict) and result.get("decision") == "mask":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("CONTENT_PROVIDER_MASK_UNSUPPORTED")
            # 根据 not isinstance(result, dict) or result.get('decision') not in {'allow', 'block',… 选择对应业务分支。
            if not isinstance(result, dict) or result.get("decision") not in {"allow", "block", "warn", "log"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("content_provider_response_invalid")
            # 准备 attempt.decision，作为当前流程的中间状态或输出数据。
            attempt.decision = result
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return result
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _provider_error(policy, "cloud", exc)


# 业务意图：正式检测和预览共用启用状态、云服务类型筛选，再逐项合并调用结果。
async def _provider_decisions(
    session,
    *,
    policy: ContentSafetyPolicy,
    enterprise_id: int,
    stage: str,
    text: str,
    model: str,
    protocol: str,
    configs: list[ContentSafetyProviderConfig] | None = None,
    evidence: DetectionEvidence | None = None,
) -> list[tuple[ContentSafetyProviderConfig, dict[str, Any]]]:
    """正式检测和预览共用启用状态、云服务类型筛选，再逐项合并调用结果。"""

    # 根据 not policy.cloud_enabled 选择对应业务分支。
    if not policy.cloud_enabled:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return []
    # 显式列表来自预览快照；逐服务解析引用，跳过项和短路后的服务不查询凭据。
    resolve_saved_credential = configs is not None
    # 根据 configs is None 选择对应业务分支。
    if configs is None:
        # 调用 all 获取 configs，供后续业务分支继续处理。
        configs = (
            (
                await session.execute(
                    select(ContentSafetyProviderConfig).where(
                        ContentSafetyProviderConfig.enterprise_id == enterprise_id,
                        ContentSafetyProviderConfig.enabled.is_(True),
                        ContentSafetyProviderConfig.deleted_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
    # 准备 selected，作为当前流程的中间状态或输出数据。
    selected = [
        config
        for config in configs
        if getattr(config, "enabled", False) is True
        and str((config.public_config or {}).get("tier") or "cloud") == "cloud"
    ]
    # 准备 results，作为当前流程的中间状态或输出数据。
    results: list[tuple[ContentSafetyProviderConfig, dict[str, Any]]] = []
    # 准备 audit，作为当前流程的中间状态或输出数据。
    audit = evidence if evidence is not None else DetectionEvidence()
    # 遍历 selected，逐项执行当前集合的处理逻辑。
    for config in selected:
        # 调用 _provider_decision 获取 result，供后续业务分支继续处理。
        result = await _provider_decision(
            session,
            config=config,
            policy=policy,
            enterprise_id=enterprise_id,
            stage=stage,
            text=text,
            model=model,
            protocol=protocol,
            evidence=audit,
            resolve_saved_credential=resolve_saved_credential,
        )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        results.append((config, result))
        # 根据 _provider_rejects_immediately(result, policy.cloud_combine_strategy) 选择对应业务分支。
        if _provider_rejects_immediately(result, policy.cloud_combine_strategy):
            # 根据当前条件调整循环控制流。
            break
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return results


# 业务意图：用企业本地推理池做一次评审，独立会话避免污染网关事务。
async def _local_provider_decision(
    *,
    policy: ContentSafetyPolicy,
    enterprise_id: int,
    stage: str,
    text: str,
    evidence: DetectionEvidence | None = None,
    review_context: review_usage.ReviewContext | None = None,
) -> tuple[Any, dict[str, Any]]:
    """用企业本地推理池做一次评审，独立会话避免污染网关事务。"""

    # 准备 audit，作为当前流程的中间状态或输出数据。
    audit = evidence if evidence is not None else DetectionEvidence()
    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity = {
        "account_pool_id": getattr(policy, "local_account_pool_id", None),
        "collection_id": getattr(policy, "local_collection_id", None),
    }
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with audit.capture("local_llm", policy, identity) as attempt:
        # 调用 validate_inference_parameters 完成当前阶段的外部交互或状态处理。
        validate_inference_parameters(
            timeout_ms=policy.llm_timeout_ms,
            temperature=policy.llm_temperature,
            max_output_tokens=policy.llm_max_tokens,
        )
        # 根据 policy.local_account_pool_id is None or policy.local_collection_id is None 选择对应业务分支。
        if policy.local_account_pool_id is None or policy.local_collection_id is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("content_local_supply_reference_missing")
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with async_session() as local_session:
            # 先按集合来源和账号级能力筛选，混合能力池不能先任选一个账号。
            pool = await local_session.get(AccountPool, policy.local_account_pool_id)
            # 异步调用完成后保留 collection，供 _local_provider_decision 后续步骤使用
            collection = await local_session.get(ModelCollection, policy.local_collection_id)
            # 用 pool、collection、pool.enterprise_id、enterprise_id、collection.ente… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if (
                pool is None
                or collection is None
                or pool.enterprise_id != enterprise_id
                or collection.enterprise_id != enterprise_id
                or collection.status != "active"
            ):
                # 终止 _local_provider_decision 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("content_local_supply_unavailable")
            # 经 SimpleNamespace 取得 route，供 _local_provider_decision 后续步骤使用
            route = SimpleNamespace(
                enterprise_id=enterprise_id,
                collection_id=collection.id,
                enabled=True,
                targets=[{"pool_id": pool.id, "provider_id": pool.provider_id, "priority": 100, "weight": 1}],
            )
            # 异步调用完成后保留 candidates，供 _local_provider_decision 后续步骤使用
            candidates = await resolve_collection_candidates(
                local_session, enterprise_id, collection.id, route, "openai_chat"
            )
            # 用 candidates 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not candidates:
                # 终止 _local_provider_decision 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("content_local_model_unavailable")
            # 保存 candidate 的阶段状态，供 _local_provider_decision 后续判断与输出复用
            candidate = candidates[0]
            # 实际调用前复核即时撤销/端点身份，不把候选快照作为永久资格。
            if not await validate_frozen_collection_candidate(local_session, enterprise_id, collection.id, candidate):
                # 终止 _local_provider_decision 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("content_local_model_unavailable")
            # 异步调用完成后保留 account，供 _local_provider_decision 后续步骤使用
            account = await local_session.get(ProviderAccount, candidate["provider_account_id"])
            # 异步调用完成后保留 binding，供 _local_provider_decision 后续步骤使用
            binding = await local_session.get(ProviderAccountModel, candidate["account_model_binding_id"])
            # 用 account、binding 守住此处前置约束，不满足合法路径时立即拒绝继续
            if account is None or binding is None:
                # 终止 _local_provider_decision 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("content_local_model_unavailable")
            # 调用 adapter_for_account 获取 (_provider, adapter)，供后续业务分支继续处理。
            _provider, adapter = await adapter_for_account(local_session, account)
            # 准备 binding_id，作为当前流程的中间状态或输出数据。
            binding_id = binding.id
            # 准备 remote_model_id，作为当前流程的中间状态或输出数据。
            remote_model_id = binding.remote_model_id
            # 调用 update 完成当前阶段的外部交互或状态处理。
            attempt.identity.update(
                {
                    "binding_id": binding_id,
                    "model": remote_model_id,
                    "provider_account_id": account.id,
                    "provider_model_id": binding.provider_model_id,
                    "provider_id": _provider.id,
                    "collection_id": collection.id,
                    "endpoint_identity": binding.endpoint_identity,
                }
            )
            # 调用 getattr 获取 adapter_headers，供后续业务分支继续处理。
            adapter_headers = getattr(adapter, "headers", {})
            # 根据 isinstance(adapter_headers, dict) 选择对应业务分支。
            if isinstance(adapter_headers, dict):
                # 调用 use_headers 完成当前阶段的外部交互或状态处理。
                attempt.use_headers(adapter_headers)
            # 评审用独立会话，rollback 避免测试账户状态写回网关事务。
            await local_session.rollback()
        # 调用 replace 获取 prompt，供后续业务分支继续处理。
        prompt = policy.review_prompt.replace("{{stage}}", stage).replace("{{message}}", text)
        # 准备 audit_response，作为当前流程的中间状态或输出数据。
        audit_response: dict[str, Any] = {}
        # 调用 new_call 获取 call，供后续业务分支继续处理。
        call = review_usage.new_call(
            policy=policy,
            enterprise_id=enterprise_id,
            stage=stage,
            identity=attempt.identity,
            context=review_context,
            text=text,
        )
        # 已完成的同一审核上下文复用决定，未完成或冲突的调用禁止再次发给上游。
        previous_decision = await review_usage.begin_call(call)
        # 准备 attempt.identity['review_call_id']，作为当前流程的中间状态或输出数据。
        attempt.identity["review_call_id"] = call["id"]
        # 依据 previous_decision 区分处理路径，保证 _local_provider_decision 只执行适用分支
        if previous_decision is not None:
            # 为 _local_provider_decision 固定 replayed_decision 的成员与顺序，后续处理以此集合为边界
            replayed_decision = {"decision": previous_decision.decision}
            # 保存 attempt.decision 的阶段状态，供 _local_provider_decision 后续判断与输出复用
            attempt.decision = replayed_decision
            # 通过 attempt.identity.update 维护 _local_provider_decision 的阶段集合，使后续成员处理基于最新状态
            attempt.identity.update(previous_decision.identity)
            # 保存 attempt.identity['replayed'] 的阶段状态，供 _local_provider_decision 后续判断与输出复用
            attempt.identity["replayed"] = True
            # 将 replayed_decision、SimpleNamespace、previous_decision.i… 交还调用方，作为 _local_provider_decision 的处理结果
            return SimpleNamespace(id=f"local:{previous_decision.identity['binding_id']}"), replayed_decision
        # 准备 failure，作为当前流程的中间状态或输出数据。
        failure: BaseException | None = None
        # 准备 decision，作为当前流程的中间状态或输出数据。
        decision = None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 infer 获取 result，供后续业务分支继续处理。
            async with review_dispatch_capacity(
                candidate=candidate,
                enterprise_id=enterprise_id,
                collection_id=policy.local_collection_id,
                call_id=call["id"],
                timeout_ms=policy.llm_timeout_ms,
                alternatives=candidates[1:],
            ) as selected:
                # 依据 selected、candidate 区分处理路径，保证 _local_provider_decision 只执行适用分支
                if selected["provider_account_id"] != candidate["provider_account_id"]:
                    # Only a pre-send capacity rejection may choose another explicit account source.
                    async with async_session() as selected_session:
                        # 用 validate_frozen_collection_candidate、selected_session、enterprise… 守住此处前置约束，不满足合法路径时立即拒绝继续
                        if not await validate_frozen_collection_candidate(
                            selected_session, enterprise_id, policy.local_collection_id, selected
                        ):
                            # 终止 _local_provider_decision 此条失败路径，将异常交给调用方决定后续处理
                            raise ValueError("content_local_model_unavailable")
                        # 异步调用完成后保留 selected_account，供 _local_provider_decision 后续步骤使用
                        selected_account = await selected_session.get(ProviderAccount, selected["provider_account_id"])
                        # 用 selected_account 守住此处前置约束，不满足合法路径时立即拒绝继续
                        if selected_account is None:
                            # 终止 _local_provider_decision 此条失败路径，将异常交给调用方决定后续处理
                            raise ValueError("content_local_model_unavailable")
                        # 异步调用完成后保留 (_selected_provider, adapter)，供 _local_provider_decision 后续步骤使用
                        _selected_provider, adapter = await adapter_for_account(selected_session, selected_account)
                        # 回滚事务，撤销尚未提交的数据库变更
                        await selected_session.rollback()
                    # 等待 review_usage.rebind_pending_call 完成 _local_provider_decision 此阶段的边界操作
                    await review_usage.rebind_pending_call(call["id"], enterprise_id=enterprise_id, candidate=selected)
                    # 为 _local_provider_decision 固定 (binding_id, remote_model_id) 的成员与顺序，后续处理以此集合为边界
                    binding_id, remote_model_id = selected["account_model_binding_id"], selected["provider_model_name"]
                    # 通过 attempt.identity.update 维护 _local_provider_decision 的阶段集合，使后续成员处理基于最新状态
                    attempt.identity.update(
                        {
                            "binding_id": binding_id,
                            "model": remote_model_id,
                            "provider_account_id": selected["provider_account_id"],
                            "provider_id": selected["provider_id"],
                            "provider_model_id": selected["provider_model_id"],
                            "endpoint_identity": selected["endpoint_identity"],
                            "account_pool_id": selected["target_pool_id"],
                        }
                    )
                    # 经 getattr 取得 selected_headers，供 _local_provider_decision 后续步骤使用
                    selected_headers = getattr(adapter, "headers", {})
                    # 依据 isinstance、selected_headers、dict 区分处理路径，保证 _local_provider_decision 只执行适用分支
                    if isinstance(selected_headers, dict):
                        # 调用 attempt.use_headers 完成 _local_provider_decision 此阶段的边界操作
                        attempt.use_headers(selected_headers)
                # 异步调用完成后保留 result，供 _local_provider_decision 后续步骤使用
                result = await adapter.infer(
                    model=remote_model_id,
                    prompt=f"{policy.system_prompt}\n\n{prompt}",
                    max_output_tokens=policy.llm_max_tokens,
                    temperature=policy.llm_temperature,
                    timeout_ms=policy.llm_timeout_ms,
                    audit_response=audit_response,
                )
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 loads 获取 decision，供后续业务分支继续处理。
                decision = json.loads(result["output"])
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("content_local_response_invalid") from None
            # 根据 isinstance(decision, dict) and decision.get('decision') == 'mask' 选择对应业务分支。
            if isinstance(decision, dict) and decision.get("decision") == "mask":
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("CONTENT_PROVIDER_MASK_UNSUPPORTED")
            # 根据 not isinstance(decision, dict) or decision.get('decision') not in {'allow', 'bloc… 选择对应业务分支。
            if not isinstance(decision, dict) or decision.get("decision") not in {"allow", "block", "warn", "log"}:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise ValueError("content_local_response_invalid")
            # 准备 attempt.decision，作为当前流程的中间状态或输出数据。
            attempt.decision = decision
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return SimpleNamespace(id=f"local:{binding_id}"), decision
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except BaseException as exc:
            # 准备 failure，作为当前流程的中间状态或输出数据。
            failure = exc
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 get 获取 attempt.http_status，供后续业务分支继续处理。
            attempt.http_status = audit_response.get("http_status")
            # 调用 get 获取 attempt.response，供后续业务分支继续处理。
            attempt.response = audit_response.get("body")
            # 根据 attempt.response is None and failure is None 选择对应业务分支。
            if attempt.response is None and failure is None:
                # 准备 attempt.response，作为当前流程的中间状态或输出数据。
                attempt.response = result
            # 调用 finish_call 完成当前阶段的外部交互或状态处理。
            await review_usage.finish_call(
                call["id"],
                response=audit_response,
                decision=decision.get("decision") if isinstance(decision, dict) and failure is None else None,
                failure=failure,
            )


# 业务意图：独立读取生效脱敏规则，不以检测策略启用状态作为条件。
async def _active_masking_rules(session: Any, enterprise_id: int) -> list[Any]:
    """独立读取生效脱敏规则，不以检测策略启用状态作为条件。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return list(
        (
            await session.execute(
                select(MaskingRule)
                .where(
                    MaskingRule.enterprise_id == enterprise_id,
                    MaskingRule.is_active.is_(True),
                    MaskingRule.deleted_at.is_(None),
                )
                .order_by(MaskingRule.priority.desc(), MaskingRule.id)
            )
        )
        .scalars()
        .all()
    )


# 业务意图：按脱敏、regex、CEL、云/本地 LLM 顺序评估，返回动作与改写结果。
async def evaluate_content(
    session,
    *,
    enterprise_id: int,
    protocol: str,
    model: str,
    stage: str,
    value: Any,
    policy: Any | None = None,
    detection_rules: list[Any] | None = None,
    masking_rules: list[Any] | None = None,
    cel_rules: list[Any] | None = None,
    provider_configs: list[ContentSafetyProviderConfig] | None = None,
    review_context: review_usage.ReviewContext | None = None,
) -> ContentSafetyEvaluation:
    """按脱敏、regex、CEL、云/本地 LLM 顺序评估，返回动作与改写结果。

    调用时机：网关入站 body、非流式输出、流式聚合输出，以及控制面预览。
    输入脱敏不受检测开关影响；脱敏失败或规则阻断后停止后续检测。
    """

    # 调用 perf_counter 获取 started，供后续业务分支继续处理。
    started = time.perf_counter()
    # 根据 policy is None 选择对应业务分支。
    if policy is None and not (stage == "output" and not output_validation_available()):
        # Query errors propagate: unknown configuration never means disabled.
        policy = await _content_policy(session, enterprise_id)
    # 调用 DetectionCoverage 获取 coverage，供后续业务分支继续处理。
    coverage = DetectionCoverage(policy, stage, explicit_providers=provider_configs is not None)
    # 根据 coverage.reason == 'output_validation_deferred' 选择对应业务分支。
    if coverage.reason == "output_validation_deferred":
        # 不序列化、截断或计算输出内容哈希；只记录该阶段未执行。
        return ContentSafetyEvaluation(
            value,
            "allow",
            None,
            [],
            None,
            max(0, int((time.perf_counter() - started) * 1000)),
            False,
            coverage=coverage.snapshot(),
        )
    # 脱敏规则独立生效，不能由检测总开关或输入检测开关绕过。
    active_masking_rules = masking_rules
    # 根据 coverage.reason and stage == 'input' and (active_masking_rules is None) 选择对应业务分支。
    if coverage.reason and stage == "input" and active_masking_rules is None:
        # 调用 _active_masking_rules 获取 active_masking_rules，供后续业务分支继续处理。
        active_masking_rules = await _active_masking_rules(session, enterprise_id)
    # 根据 coverage.reason and (stage != 'input' or not any((getattr(rule, 'is_active', True… 选择对应业务分支。
    if coverage.reason and (
        stage != "input" or not any(getattr(rule, "is_active", True) for rule in active_masking_rules or [])
    ):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ContentSafetyEvaluation(
            value,
            "allow",
            None,
            [],
            None,
            max(0, int((time.perf_counter() - started) * 1000)),
            False,
            coverage=coverage.snapshot(),
        )

    # This request's transaction is the capability snapshot. There is no shared
    # negative cache: a publish committed before admission starts is visible on
    # every instance. Disabled detection and masking are checked independently.
    # Enabled policies retain their size limit even when detector lists are empty.
    text = _serialized(value)
    # 经 hashlib.sha256(…).hexdigest 取得 content_hash，供 evaluate_content 后续步骤使用
    content_hash = hashlib.sha256(text.encode()).hexdigest()

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 validate_content_limit 获取 maximum，供后续业务分支继续处理。
        maximum = validate_content_limit(getattr(policy, "max_content_chars", DEFAULT_MAX_CONTENT_CHARS))
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError as exc:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ContentSafetyEvaluation(
            None,
            "block",
            None,
            [],
            content_hash,
            max(0, int((time.perf_counter() - started) * 1000)),
            error_code=str(exc),
            coverage=coverage.snapshot(stop_reason="invalid_content_limit"),
        )
    # 调用 len 获取 input_chars，供后续业务分支继续处理。
    input_chars = len(text)

    # 准备 current，作为当前流程的中间状态或输出数据。
    current = value
    # 准备 matched，作为当前流程的中间状态或输出数据。
    matched: list[str] = []
    # 准备 matched_rules，作为当前流程的中间状态或输出数据。
    matched_rules: list[dict[str, Any]] = []
    # 调用 set 获取 sources，供后续业务分支继续处理。
    sources: set[str] = set()
    # 准备 action，作为当前流程的中间状态或输出数据。
    action = "log"
    # 准备 severity，作为当前流程的中间状态或输出数据。
    severity = None
    # 准备 provider_name，作为当前流程的中间状态或输出数据。
    provider_name = None
    # 准备 error_code，作为当前流程的中间状态或输出数据。
    error_code = None
    # 调用 DetectionEvidence 获取 evidence，供后续业务分支继续处理。
    evidence = DetectionEvidence()

    # 业务意图：每次改写后重新判长，保留已执行证据及尚未执行检测器的停止原因。
    def reject_oversize() -> ContentSafetyEvaluation | None:
        """每次改写后重新判长，保留已执行证据及尚未执行检测器的停止原因。"""
        # 准备 coverage.content_size，作为当前流程的中间状态或输出数据。
        coverage.content_size = {"input_chars": input_chars, "current_chars": len(text), "max_chars": maximum}
        # 根据 len(text) <= maximum 选择对应业务分支。
        if len(text) <= maximum:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ContentSafetyEvaluation(
            output=None,
            action="block",
            severity=None,
            matched_paths=matched,
            content_hash=content_hash,
            latency_ms=max(0, int((time.perf_counter() - started) * 1000)),
            error_code="CONTENT_INPUT_TOO_LARGE",
            provider=provider_name,
            sources=tuple(source for source in CONTENT_SAFETY_SOURCES if source in sources),
            matched_rules=tuple(matched_rules),
            llm_sensitive=evidence.llm_sensitive,
            llm_response_json=evidence.for_source("local_llm"),
            provider_response_json=evidence.for_source("cloud"),
            error_message=evidence.error_message,
            coverage=coverage.snapshot(attempts=evidence.attempts, stop_reason="content_too_large"),
        )

    # 根据 (rejection := reject_oversize()) 选择对应业务分支。
    if rejection := reject_oversize():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return rejection
    # 完成所有前置规则后，检测与转发共同使用 current；失败不暴露半成品。
    if active_masking_rules is None:
        # 调用 _active_masking_rules 获取 active_masking_rules，供后续业务分支继续处理。
        active_masking_rules = await _active_masking_rules(session, enterprise_id)
    # 调用 sorted 获取 active_masking_rules，供后续业务分支继续处理。
    active_masking_rules = sorted(
        (rule for rule in active_masking_rules if getattr(rule, "is_active", True)),
        key=lambda rule: getattr(rule, "priority", 0) or 0,
        reverse=True,
    )
    # 调用 begin 完成当前阶段的外部交互或状态处理。
    coverage.begin("mask")
    # 只有多条规则与字符串参数协议共享解析；单规则和结构化协议保留直接处理。
    argument_cache = (
        MaskingArgumentCache()
        if len(active_masking_rules) > 1 and protocol in ("openai_chat", "openai_responses")
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else None
    )
    # 提前阻断也必须释放本阶段原文，不能把解析树留到后续异步检测中。
    try:
        # 仍按已确定优先级逐条运行，不合并匹配、替换次数或审计证据。
        for rule in active_masking_rules:
            # 每条规则仍独立记录实际执行时间，复用不省略规则覆盖记录。
            rule_started = time.perf_counter()
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 配置验证保持在本条规则执行时，失败顺序与原有阻断策略一致。
                pattern, replacement = compile_masking_rule(rule)
                # 经 mask_input 取得 (current, replacements)，供 evaluate_content 后续步骤使用
                current, replacements = mask_input(
                    current, protocol, pattern, replacement, argument_cache=argument_cache
                )
            # 捕获此处列出的异常，按该分支的规则处理失败
            except (ValueError, re.error, IndexError, TypeError) as exc:
                # 原有失败规则与配置指纹仍完整保留，返回结果不暴露半成品正文。
                coverage.rule("mask", rule_started, failed=True)
                # 通过 sources.add 维护 evaluate_content 的阶段集合，使后续成员处理基于最新状态
                sources.add("mask")
                # 通过 matched.append 维护 evaluate_content 的阶段集合，使后续成员处理基于最新状态
                matched.append(f"mask:{rule.id}:error")
                # 通过 matched_rules.append 维护 evaluate_content 的阶段集合，使后续成员处理基于最新状态
                matched_rules.append(
                    _rule_snapshot(
                        rule,
                        "mask",
                        policy,
                        failed=True,
                        effective_action="block",
                        action_source="invalid_configuration",
                    )
                )
                # 将 ContentSafetyEvaluation、matched、content_hash、max、tuple 交还调用方，作为 evaluate_content 的处理结果
                return ContentSafetyEvaluation(
                    output=None,
                    action="block",
                    severity=None,
                    matched_paths=matched,
                    content_hash=content_hash,
                    latency_ms=max(0, int((time.perf_counter() - started) * 1000)),
                    error_code="CONTENT_MASK_CONTENT_UNSUPPORTED"
                    if str(exc) == "CONTENT_MASK_CONTENT_UNSUPPORTED"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else "CONTENT_MASK_CONFIGURATION_INVALID",
                    sources=("mask",),
                    matched_rules=tuple(matched_rules),
                    coverage=coverage.snapshot(blocked=True),
                )
            # 是否命中与实际替换数仍由本条规则的完整遍历决定。
            coverage.rule("mask", rule_started, matched=bool(replacements))
            # 推进 coverage.detectors['mask']['replacements'] 的累计状态，让后续判定包含本轮处理结果
            coverage.detectors["mask"]["replacements"] += replacements
            # 依据 replacements 区分处理路径，保证 evaluate_content 只执行适用分支
            if replacements:
                # 每次改写仍立即序列化，后续检测和最终审计使用相同正文。
                text = _serialized(current)
                # 通过 matched.append 维护 evaluate_content 的阶段集合，使后续成员处理基于最新状态
                matched.append(f"mask:{rule.id}")
                # 通过 matched_rules.append 维护 evaluate_content 的阶段集合，使后续成员处理基于最新状态
                matched_rules.append(_rule_snapshot(rule, "mask", policy, effective_action="mask"))
                # 通过 sources.add 维护 evaluate_content 的阶段集合，使后续成员处理基于最新状态
                sources.add("mask")
                # 保存 action 的阶段状态，供 evaluate_content 后续判断与输出复用
                action = "mask"
                # 本次超限就拒绝，不能等待后面的规则再缩短正文。
                if rejection := reject_oversize():
                    # 将 rejection 交还调用方，作为 evaluate_content 的处理结果
                    return rejection
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 成功、配置错误和超限早退共用清理；后续 SQL 或云检测不持有解析内容。
        if argument_cache is not None:
            # 通过 argument_cache.clear 维护 evaluate_content 的阶段集合，使后续成员处理基于最新状态
            argument_cache.clear()
    # 根据 coverage.reason 选择对应业务分支。
    if coverage.reason:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ContentSafetyEvaluation(
            current,
            action if matched else "allow",
            None,
            matched,
            content_hash,
            max(0, int((time.perf_counter() - started) * 1000)),
            sources=tuple(sources),
            matched_rules=tuple(matched_rules),
            coverage=coverage.snapshot(),
            # 检测关闭仍可执行前置脱敏，只把最终正文的有界前缀交给审计。
            _audit_excerpt=text[:512] if matched and current is not None else None,
        )
    # Missing policies always have a coverage reason and return above, after
    # independent masking. Only an effective detection policy reaches this point.
    assert policy is not None
    # 根据 policy.regex_enabled 选择对应业务分支。
    if policy.regex_enabled:
        # 调用 begin 完成当前阶段的外部交互或状态处理。
        coverage.begin("regex")
        # 准备 active_detection_rules，作为当前流程的中间状态或输出数据。
        active_detection_rules = detection_rules
        # 根据 active_detection_rules is None 选择对应业务分支。
        if active_detection_rules is None:
            # 调用 all 获取 active_detection_rules，供后续业务分支继续处理。
            active_detection_rules = (
                (
                    await session.execute(
                        select(ContentDetectionRule)
                        .where(
                            ContentDetectionRule.enterprise_id == enterprise_id,
                            ContentDetectionRule.enabled.is_(True),
                            ContentDetectionRule.deleted_at.is_(None),
                            ContentDetectionRule.scope.in_((stage, "both")),
                        )
                        .order_by(ContentDetectionRule.priority.desc(), ContentDetectionRule.id)
                    )
                )
                .scalars()
                .all()
            )
        # 遍历 active_detection_rules，逐项执行当前集合的处理逻辑。
        for rule in active_detection_rules:
            # 根据 getattr(rule, 'enabled', True) is False or getattr(rule, 'scope', 'both') not in… 选择对应业务分支。
            if getattr(rule, "enabled", True) is False or getattr(rule, "scope", "both") not in {stage, "both"}:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 perf_counter 获取 rule_started，供后续业务分支继续处理。
            rule_started = time.perf_counter()
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _compiled 获取 pattern，供后续业务分支继续处理。
                pattern = _compiled(rule)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except re.error:
                # 调用 rule 完成当前阶段的外部交互或状态处理。
                coverage.rule("regex", rule_started, failed=True)
                # 调用 add 完成当前阶段的外部交互或状态处理。
                sources.add("regex")
                # 规则本身非法时按 llm_failure_mode 决定阻断还是跳过。
                if policy.llm_failure_mode == "block":
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    matched.append(f"regex:{rule.id}:error")
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    matched_rules.append(
                        _rule_snapshot(
                            rule, "regex", policy, failed=True, effective_action="block", action_source="failure_mode"
                        )
                    )
                    # 准备 action，作为当前流程的中间状态或输出数据。
                    action = "block"
                    # 准备 error_code，作为当前流程的中间状态或输出数据。
                    error_code = "content_rule_invalid"
                    # 根据当前条件调整循环控制流。
                    break
                # 根据当前条件调整循环控制流。
                continue
            # 调用 bool 获取 triggered，供后续业务分支继续处理。
            triggered = bool(pattern.search(text))
            # 根据 not triggered 选择对应业务分支。
            if not triggered:
                # 调用 rule 完成当前阶段的外部交互或状态处理。
                coverage.rule("regex", rule_started)
                # 根据当前条件调整循环控制流。
                continue
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 resolve_rule_action 获取 rule_action，供后续业务分支继续处理。
                rule_action = resolve_rule_action(rule, policy, "regex")
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except ValueError as exc:
                # 准备 (rule_action, error_code)，作为当前流程的中间状态或输出数据。
                rule_action, error_code = "block", str(exc)
            # 调用 merge_content_action 获取 action，供后续业务分支继续处理。
            action = merge_content_action(action if matched else "allow", rule_action)
            # 调用 rule 完成当前阶段的外部交互或状态处理。
            coverage.rule("regex", rule_started, matched=True, failed=error_code is not None)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            matched.append(f"regex:{rule.id}" + (":error" if error_code else ""))
            # 调用 append 完成当前阶段的外部交互或状态处理。
            matched_rules.append(
                _rule_snapshot(
                    rule,
                    "regex",
                    policy,
                    effective_action=rule_action,
                    failed=error_code is not None,
                    action_source="invalid_configuration" if error_code else None,
                )
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            sources.add("regex")
            # 准备 severity，作为当前流程的中间状态或输出数据。
            severity = rule.severity
            # 根据 action == 'block' 选择对应业务分支。
            if action == "block":
                # 根据当前条件调整循环控制流。
                break
    # 根据 error_code or action == 'block' 选择对应业务分支。
    if error_code or action == "block":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ContentSafetyEvaluation(
            output=current,
            action=action,
            severity=severity,
            matched_paths=matched,
            content_hash=content_hash,
            latency_ms=max(0, int((time.perf_counter() - started) * 1000)),
            error_code=error_code,
            sources=tuple(source for source in CONTENT_SAFETY_SOURCES if source in sources),
            matched_rules=tuple(matched_rules),
            coverage=coverage.snapshot(blocked=True),
            # 本地规则阻断仍记录正文证据，复用最终文本前缀而不再完整编码。
            _audit_excerpt=text[:512] if matched and current is not None else None,
        )
    # 根据 policy.cel_enabled 选择对应业务分支。
    if policy.cel_enabled:
        # 调用 begin 完成当前阶段的外部交互或状态处理。
        coverage.begin("cel")

        # 装配 Environment, celtypes 依赖，使 evaluate_content 使用标准接口完成其职责
        from celpy import Environment, celtypes

        # 调用 Environment 获取 environment，供后续业务分支继续处理。
        environment = Environment()
        # 准备 active_cel_rules，作为当前流程的中间状态或输出数据。
        active_cel_rules = cel_rules
        # 根据 active_cel_rules is None 选择对应业务分支。
        if active_cel_rules is None:
            # 调用 all 获取 active_cel_rules，供后续业务分支继续处理。
            active_cel_rules = (
                (
                    await session.execute(
                        select(CelRule)
                        .where(
                            CelRule.enterprise_id == enterprise_id,
                            CelRule.enabled.is_(True),
                            CelRule.deleted_at.is_(None),
                            CelRule.scope.in_((stage, "both")),
                        )
                        .order_by(CelRule.priority.desc(), CelRule.id)
                    )
                )
                .scalars()
                .all()
            )
        # 脱敏已完成，CEL 只读正文；仅在本次检测内延迟复用不可变字符串，不缓存输入或判断。
        cel_content: celtypes.StringType | None = None
        # 遍历 active_cel_rules，逐项执行当前集合的处理逻辑。
        for rule in active_cel_rules:
            # 根据 getattr(rule, 'enabled', True) is False or getattr(rule, 'scope', 'both') not in… 选择对应业务分支。
            if getattr(rule, "enabled", True) is False or getattr(rule, "scope", "both") not in {stage, "both"}:
                # 根据当前条件调整循环控制流。
                continue
            # 调用 perf_counter 获取 rule_started，供后续业务分支继续处理。
            rule_started = time.perf_counter()
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 只复用当前企业/规则/表达式的语法树，执行器、函数绑定和请求上下文每次独立创建。
                # Persisted rules used Python regex in CEL 0.2; retain lookarounds and Unicode semantics after upgrading.
                program = environment.program(
                    compile_cel_expression(enterprise_id, rule.id, rule.expression),
                    functions={
                        "matches": lambda text, pattern: celtypes.BoolType(re.search(pattern, text) is not None)
                    },
                )
                # 编译成功才转换正文，保留空规则、跳过和编译失败时不分配正文副本的行为。
                if cel_content is None:
                    # 经 celtypes.StringType 取得 cel_content，供 evaluate_content 后续步骤使用
                    cel_content = celtypes.StringType(text)
                # 每条规则仍使用独立变量字典和执行器，只共享不可变的正文值。
                triggered = bool(
                    program.evaluate(
                        {
                            "content": cel_content,
                            "model": celtypes.StringType(model),
                            "protocol": celtypes.StringType(protocol),
                        }
                    )
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception:
                # 调用 rule 完成当前阶段的外部交互或状态处理。
                coverage.rule("cel", rule_started, failed=True)
                # 调用 add 完成当前阶段的外部交互或状态处理。
                sources.add("cel")
                # 根据 policy.llm_failure_mode == 'block' 选择对应业务分支。
                if policy.llm_failure_mode == "block":
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    matched.append(f"cel:{rule.id}:error")
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    matched_rules.append(
                        _rule_snapshot(
                            rule, "cel", policy, failed=True, effective_action="block", action_source="failure_mode"
                        )
                    )
                    # 准备 action，作为当前流程的中间状态或输出数据。
                    action = "block"
                    # 准备 error_code，作为当前流程的中间状态或输出数据。
                    error_code = "cel_rule_evaluation_failed"
                    # 根据当前条件调整循环控制流。
                    break
                # 根据当前条件调整循环控制流。
                continue
            # 根据 triggered 选择对应业务分支。
            if triggered:
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 调用 resolve_rule_action 获取 rule_action，供后续业务分支继续处理。
                    rule_action = resolve_rule_action(rule, policy, "cel")
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except ValueError as exc:
                    # 准备 (rule_action, error_code)，作为当前流程的中间状态或输出数据。
                    rule_action, error_code = "block", str(exc)
                # 调用 merge_content_action 获取 action，供后续业务分支继续处理。
                action = merge_content_action(action if matched else "allow", rule_action)
                # 调用 rule 完成当前阶段的外部交互或状态处理。
                coverage.rule("cel", rule_started, matched=True, failed=error_code is not None)
                # 调用 append 完成当前阶段的外部交互或状态处理。
                matched.append(f"cel:{rule.id}" + (":error" if error_code else ""))
                # 调用 append 完成当前阶段的外部交互或状态处理。
                matched_rules.append(
                    _rule_snapshot(
                        rule,
                        "cel",
                        policy,
                        effective_action=rule_action,
                        failed=error_code is not None,
                        action_source="invalid_configuration" if error_code else None,
                    )
                )
                # 调用 add 完成当前阶段的外部交互或状态处理。
                sources.add("cel")
                # 准备 severity，作为当前流程的中间状态或输出数据。
                severity = rule.severity
                # 根据 action == 'block' 选择对应业务分支。
                if action == "block":
                    # 根据当前条件调整循环控制流。
                    break
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 rule 完成当前阶段的外部交互或状态处理。
                coverage.rule("cel", rule_started)
        # 不让正文副本跨过 CEL 阶段，在云检测或本地模型的异步等待前释放本地引用。
        cel_content = None
    # 根据 error_code or action == 'block' 选择对应业务分支。
    if error_code or action == "block":
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return ContentSafetyEvaluation(
            output=current,
            action=action,
            severity=severity,
            matched_paths=matched,
            content_hash=content_hash,
            latency_ms=max(0, int((time.perf_counter() - started) * 1000)),
            error_code=error_code,
            sources=tuple(source for source in CONTENT_SAFETY_SOURCES if source in sources),
            matched_rules=tuple(matched_rules),
            coverage=coverage.snapshot(blocked=True),
            # CEL阻断或失败仍记录当前正文前缀，不缓存规则决策或完整文本。
            _audit_excerpt=text[:512] if matched and current is not None else None,
        )
    # 根据 policy.local_llm_enabled or policy.cloud_enabled or provider_configs is not None 选择对应业务分支。
    if policy.local_llm_enabled or policy.cloud_enabled or provider_configs is not None:
        # 准备 decisions，作为当前流程的中间状态或输出数据。
        decisions: list[tuple[Any, dict[str, Any]]] = []
        # 根据 policy.cloud_enabled or provider_configs is not None 选择对应业务分支。
        if policy.cloud_enabled or provider_configs is not None:
            # 调用 begin 完成当前阶段的外部交互或状态处理。
            coverage.begin("cloud")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _provider_decisions 获取 decisions，供后续业务分支继续处理。
                decisions = await _provider_decisions(
                    session,
                    policy=policy,
                    enterprise_id=enterprise_id,
                    stage=stage,
                    text=text,
                    model=model,
                    protocol=protocol,
                    configs=provider_configs,
                    evidence=evidence,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 配置查询等调用前异常也只影响云端，继续策略仍允许本地检测。
                evidence.record_unattributed_error("cloud", policy, exc)
                # 调用 append 完成当前阶段的外部交互或状态处理。
                decisions.append((None, _provider_error(policy, "cloud", exc)))
            # 根据 any((decision['decision'] != 'allow' for _, decision in decisions)) 选择对应业务分支。
            if any(decision["decision"] != "allow" for _, decision in decisions):
                # 调用 add 完成当前阶段的外部交互或状态处理。
                sources.add("cloud")
        # 调用 any 获取 must_block，供后续业务分支继续处理。
        must_block = any(
            _provider_rejects_immediately(decision, policy.cloud_combine_strategy) for _, decision in decisions
        )
        # 根据 policy.local_llm_enabled and (not must_block) 选择对应业务分支。
        if policy.local_llm_enabled and not must_block:
            # 调用 begin 完成当前阶段的外部交互或状态处理。
            coverage.begin("local_llm")
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 _local_provider_decision 获取 local_decision，供后续业务分支继续处理。
                local_decision = await _local_provider_decision(
                    policy=policy,
                    enterprise_id=enterprise_id,
                    stage=stage,
                    text=text,
                    evidence=evidence,
                    review_context=review_context,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 调用 record_unattributed_error 完成当前阶段的外部交互或状态处理。
                evidence.record_unattributed_error("local_llm", policy, exc)
                # 准备 local_decision，作为当前流程的中间状态或输出数据。
                local_decision = (None, _provider_error(policy, "local_llm", exc))
            # 调用 append 完成当前阶段的外部交互或状态处理。
            decisions.append(local_decision)
            # 根据 local_decision[1]['decision'] != 'allow' 选择对应业务分支。
            if local_decision[1]["decision"] != "allow":
                # 调用 add 完成当前阶段的外部交互或状态处理。
                sources.add("local_llm")
        # 准备 successful，作为当前流程的中间状态或输出数据。
        successful = [decision for _, decision in decisions if decision["decision"] != "error"]
        # 准备 blocking，作为当前流程的中间状态或输出数据。
        blocking = [decision for decision in successful if decision["decision"] == "block"]
        # AND 仅合并成功响应；失败继续既不算通过，也不清除已有判断。
        should_block = bool(blocking) and (policy.cloud_combine_strategy != "and" or len(blocking) == len(successful))
        # 遍历 decisions，逐项执行当前集合的处理逻辑。
        for config, decision in decisions:
            # 调用 str 获取 provider_action，供后续业务分支继续处理。
            provider_action = str(decision["decision"])
            # 根据 provider_action == 'error' 选择对应业务分支。
            if provider_action == "error":
                # 根据 'provider:error' not in matched 选择对应业务分支。
                if "provider:error" not in matched:
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    matched.append("provider:error")
                # 准备 error_code，作为当前流程的中间状态或输出数据。
                error_code = decision["error_code"]
                # 准备 must_block，作为当前流程的中间状态或输出数据。
                must_block = must_block or decision["failure_mode"] == "block"
                # 根据当前条件调整循环控制流。
                continue
            # 准备 provider_name，作为当前流程的中间状态或输出数据。
            provider_name = str(getattr(config, "provider", None) or getattr(config, "id", "provider"))[:32]
            # 根据 provider_action == 'allow' 选择对应业务分支。
            if provider_action == "allow":
                # 根据当前条件调整循环控制流。
                continue
            # 调用 append 完成当前阶段的外部交互或状态处理。
            matched.append(f"provider:{config.id}")
            # 调用 str 获取 severity，供后续业务分支继续处理。
            severity = str(decision.get("severity") or severity or "medium")
            # 根据 provider_action in {'warn', 'log'} 选择对应业务分支。
            if provider_action in {"warn", "log"}:
                # 调用 merge_content_action 获取 action，供后续业务分支继续处理。
                action = merge_content_action(action, provider_action)
        # 根据 must_block or should_block 选择对应业务分支。
        if must_block or should_block:
            # 准备 action，作为当前流程的中间状态或输出数据。
            action = "block"
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return ContentSafetyEvaluation(
        output=current,
        action=action if matched else "allow",
        severity=severity,
        matched_paths=matched,
        content_hash=content_hash,
        latency_ms=max(0, int((time.perf_counter() - started) * 1000)),
        provider=provider_name,
        error_code=error_code,
        sources=tuple(source for source in CONTENT_SAFETY_SOURCES if source in sources),
        matched_rules=tuple(matched_rules),
        llm_sensitive=evidence.llm_sensitive,
        llm_response_json=evidence.for_source("local_llm"),
        provider_response_json=evidence.for_source("cloud"),
        error_message=evidence.error_message,
        coverage=coverage.snapshot(attempts=evidence.attempts, blocked=action == "block"),
        # 各检测来源复用最终正文前缀；无命中或无输出时保持不记录摘录。
        _audit_excerpt=text[:512] if matched and current is not None else None,
    )


# 业务意图：评估后写校验事件；动作为 block 时抛 ContentSafetyRejectedError。
async def validate_content(
    session,
    *,
    enterprise_id: int,
    user_id: int,
    access_key_id: int,
    request_id: str,
    protocol: str,
    model: str,
    stage: str,
    value: Any,
) -> Any:
    """评估后可靠交接校验事件；动作为 block 时抛 ContentSafetyRejectedError。

    Returns:
        可能被脱敏改写后的内容。

    Raises:
        ContentSafetyRejectedError: 策略要求阻断。
    """

    # 调用 evaluate_content 获取 result，供后续业务分支继续处理。
    result = await evaluate_content(
        session,
        enterprise_id=enterprise_id,
        protocol=protocol,
        model=model,
        stage=stage,
        value=value,
        review_context=review_usage.ReviewContext("runtime", request_id, request_id=request_id),
    )
    # 调用 _write_content_event 完成当前阶段的外部交互或状态处理。
    await _write_content_event(
        result=result,
        enterprise_id=enterprise_id,
        user_id=user_id,
        access_key_id=access_key_id,
        request_id=request_id,
        protocol=protocol,
        model=model,
        stage=stage,
    )
    # 只有 block 会打断网关；mask/log 改写或记录后继续转发。
    if result.action == "block":
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ContentSafetyRejectedError(
            result.error_code or "content_policy_blocked",
            details=(result.coverage or {}).get("content_size")
            if result.error_code == "CONTENT_INPUT_TOO_LARGE"
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else None,
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result.output


# 业务意图：每次实际进入的检查阶段写一条汇总事件，正文证据遵循既有可见性边界。
async def _write_content_event(
    *,
    result: ContentSafetyEvaluation,
    enterprise_id: int,
    user_id: int,
    access_key_id: int,
    request_id: str,
    protocol: str,
    model: str,
    stage: str,
) -> None:
    """通过独立的审计队列传递检测事实，不使用业务数据库会话。"""
    # 准备 primary_rule，作为当前流程的中间状态或输出数据。
    primary_rule = result.primary_rule
    # 调用 get 获取 status，供后续业务分支继续处理。
    status = (result.coverage or {}).get("status", "unknown")
    # 调用 get 获取 event_type，供后续业务分支继续处理。
    event_type = EVENT_TYPES.get(status, "content_validation_error" if result.error_code else "content_policy_match")
    # Reliable audit handoff is independent of the input-policy transaction.
    await content_integrity.enqueue_event(
        ContentValidationEvent(
            enterprise_id=enterprise_id,
            user_id=user_id,
            access_key_id=access_key_id,
            request_id=request_id,
            protocol_type=protocol,
            request_model=model,
            stage=stage,
            tier=result.tier,
            event_type=event_type,
            rule_id=primary_rule["rule_id"] if primary_rule else None,
            provider=result.provider,
            decision=None if (result.coverage or {}).get("reason") == "stream_interrupted" else result.decision,
            action=result.action,
            severity=result.severity,
            content_hash=result.content_hash,
            # The evaluator owns masking. Never regenerate an excerpt from an output body.
            masked_excerpt=result._audit_excerpt if result.matched_paths and result.output is not None else None,
            matched_paths=result.matched_paths,
            latency_ms=result.latency_ms,
            error_code=result.error_code,
            llm_sensitive=result.llm_sensitive,
            llm_response_json=result.llm_response_json,
            provider_response_json=result.provider_response_json,
            error_message=result.error_message,
            metadata_json={
                "match_count": len(result.matched_paths),
                "coverage": result.coverage,
                "source_version": 1,
                "sources": list(result.sources),
                "rule_snapshot_version": 1,
                "matched_rules": list(result.matched_rules),
                "primary_rule_source": primary_rule["source"] if primary_rule else None,
            },
        ),
    )


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ContentSafetyEvaluation",
    "ContentSafetyRejectedError",
    "evaluate_content",
    "record_output_validation_deferred",
    "record_stream_validation_skip",
    "stream_output_validation_enabled",
    "validate_content",
]
