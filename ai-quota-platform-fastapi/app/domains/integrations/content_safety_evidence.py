"""内容安全检测证据：逐次保留结果、限制响应大小，并排除认证材料和任意异常正文。"""

# 模块说明：实现 content_safety_evidence 的职责、边界和可观察行为。

# 装配 Iterator 依赖，使 content_safety_evidence 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 contextmanager 依赖，使 content_safety_evidence 使用标准接口完成其职责
from contextlib import contextmanager

# 装配 dataclass, field 依赖，使 content_safety_evidence 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 hashlib 依赖，使 content_safety_evidence 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 content_safety_evidence 使用标准接口完成其职责
import json

# 装配 math 依赖，使 content_safety_evidence 使用标准接口完成其职责
import math

# 装配 re 依赖，使 content_safety_evidence 使用标准接口完成其职责
import re

# 装配 time 依赖，使 content_safety_evidence 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 content_safety_evidence 使用标准接口完成其职责
from typing import Any

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 复用共享边界 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LocalInferenceError


# 准备 MAX_RESPONSE_BYTES，作为当前流程的中间状态或输出数据。
MAX_RESPONSE_BYTES = 16 * 1024
# Bound per-cleanup key reuse; arbitrary long or diverse field names still receive full validation.
_KEY_CACHE_MAX_ENTRIES = 128
# 保存 _KEY_CACHE_MAX_CHARS 的阶段状态，供 content_safety_evidence 后续判断与输出复用
_KEY_CACHE_MAX_CHARS = 128
# 准备 SECRET_FIELDS，作为当前流程的中间状态或输出数据。
SECRET_FIELDS = {
    "authorization",
    "proxyauthorization",
    "apikey",
    "xapikey",
    "token",
    "accesstoken",
    "refreshtoken",
    "password",
    "secret",
    "clientsecret",
    "credential",
    "credentials",
    "cookie",
    "setcookie",
}
# 准备 KNOWN_ERROR_CODES，作为当前流程的中间状态或输出数据。
KNOWN_ERROR_CODES = {
    "CONTENT_PROVIDER_MASK_UNSUPPORTED",
    "content_provider_endpoint_invalid",
    "content_provider_host_not_allowed",
    "content_provider_host_unresolvable",
    "content_provider_host_unsafe",
    "content_provider_timeout_invalid",
    "content_provider_response_invalid",
    "content_local_supply_reference_missing",
    "content_local_supply_unavailable",
    "content_local_model_unavailable",
    "content_local_response_invalid",
}
# 准备 LOCAL_ERROR_CODES，作为当前流程的中间状态或输出数据。
LOCAL_ERROR_CODES = {
    "LOCAL_AUTH_FAILED",
    "LOCAL_INFERENCE_FAILED",
    "LOCAL_PROTOCOL_MISMATCH",
    "LOCAL_ENDPOINT_NOT_ALLOWED",
    "LOCAL_ENDPOINT_TIMEOUT",
    "LOCAL_RESPONSE_TOO_LARGE",
    "LOCAL_ENDPOINT_UNAVAILABLE",
    "LOCAL_ENDPOINT_DNS_CHANGED",
    "LOCAL_ENDPOINT_METADATA_BLOCKED",
    "LOCAL_PROVIDER_DISABLED",
    "LOCAL_ACCOUNT_DISABLED",
}


# 单次同步遍历的认证材料不进入审计快照，调试表示也不能输出凭据。
@dataclass(slots=True)
class _RedactionState:
    """在一次递归清理内按需持有凭据替换顺序。"""

    # 保留本次调用的认证值，既不跨调用复用，也不修改传入列表。
    secrets: list[str] = field(repr=False)
    # 首个普通字符串才准备长值优先的顺序，后续字段共享同一列表。
    replacement_order: list[str] | None = field(default=None, repr=False)
    # Only normalized field names are shared; cleaned values and credential decisions are never cached.
    normalized_keys: dict[str, str] | None = field(default=None, repr=False)

    def normalized_key(self, key: Any) -> str:
        """Reuse bounded ordinary field names while preserving custom key conversion behavior."""
        # Custom keys retain the original second str() call, including side effects and exceptions.
        if type(key) is not str or len(key) > _KEY_CACHE_MAX_CHARS:
            # 将 re.sub、str(…).lower、str、key 交还调用方，作为 normalized_key 的处理结果
            return re.sub(r"[^a-z]", "", str(key).lower())
        # Empty normalized names are valid cache values; only None means a miss.
        entries = self.normalized_keys
        # 根据 entries、normalized、entries.get、key 识别可提前完成的路径，避免继续执行后续步骤
        if entries is not None and (normalized := entries.get(key)) is not None:
            # 将 normalized 交还调用方，作为 normalized_key 的处理结果
            return normalized
        # 经 re.sub 取得 normalized，供 normalized_key 后续步骤使用
        normalized = re.sub(r"[^a-z]", "", key.lower())
        # Prepare lazily and stop admitting new names at the fixed per-call bound.
        if entries is None:
            # 为 normalized_key 固定 entries 的成员与顺序，后续处理以此集合为边界
            entries = {}
            # 保存 self.normalized_keys 的阶段状态，供 normalized_key 后续判断与输出复用
            self.normalized_keys = entries
        # 依据 _KEY_CACHE_MAX_ENTRIES、len、entries 区分处理路径，保证 normalized_key 只执行适用分支
        if len(entries) < _KEY_CACHE_MAX_ENTRIES:
            # 保存 entries[key] 的阶段状态，供 normalized_key 后续判断与输出复用
            entries[key] = normalized
        # 将 normalized 交还调用方，作为 normalized_key 的处理结果
        return normalized


# 清除嵌套 JSON 的凭据字段与实际认证值，保留既有调用签名和深度起点。
def _redact(value: Any, secrets: list[str], *, depth: int = 0) -> Any:
    """清除嵌套 JSON 的凭据字段与实际认证值；任意对象不调用 repr 或输出内部状态。"""
    # 状态随同步调用结束释放，不创建递归闭包或共享认证材料缓存。
    return _redact_value(value, _RedactionState(secrets), depth=depth)


# 递归规则与原实现相同，每个字段仅复用去重排序的准备结果。
def _redact_value(value: Any, state: _RedactionState, *, depth: int) -> Any:
    """按既有清理规则处理当前值，在一次遍历内复用认证值顺序。"""
    # 根据 depth > 16 选择对应业务分支。
    if depth > 16:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "[maximum depth exceeded]"
    # 根据 isinstance(value, dict) 选择对应业务分支。
    if isinstance(value, dict):
        # Field normalization is shared locally; credential membership and value cleanup still run per field.
        return {
            _redact_value(str(key), state, depth=depth + 1): "[REDACTED]"
            if state.normalized_key(key) in SECRET_FIELDS
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else _redact_value(item, state, depth=depth + 1)
            for key, item in value.items()
        }
    # 根据 isinstance(value, (list, tuple)) 选择对应业务分支。
    if isinstance(value, (list, tuple)):
        # 元组仍转换为列表，子项沿用同一次遍历的认证材料和深度限制。
        return [_redact_value(item, state, depth=depth + 1) for item in value]
    # 根据 isinstance(value, str) 选择对应业务分支。
    if isinstance(value, str):
        # 本地推理的 output 是 JSON 字符串，也要清理其中嵌套的凭据字段。
        if value.lstrip().startswith(("{", "[")):
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 loads 获取 nested，供后续业务分支继续处理。
                nested = json.loads(value)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (ValueError, RecursionError):
                # 执行当前业务语句，保持流程状态和副作用可追踪。
                pass
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 内嵌 JSON 继续完整清理与重编码，递归共享当前认证值顺序。
                return json.dumps(_redact_value(nested, state, depth=depth + 1), ensure_ascii=False)
        # 第一个普通字符串才准备顺序；没有字符串时不创建排序列表。
        if state.replacement_order is None:
            # 经 sorted 取得 state.replacement_order，供 _redact_value 后续步骤使用
            state.replacement_order = sorted(set(state.secrets), key=len, reverse=True)
        # 所有字段仍逐一执行长值优先替换，空值与重复值的处理规则保持原样。
        for secret in state.replacement_order:
            # 根据 secret 选择对应业务分支。
            if secret:
                # 调用 replace 获取 value，供后续业务分支继续处理。
                value = value.replace(secret, "[REDACTED]")
        # 凭据已完整替换；普通 ASCII str 本身是有效 UTF-8，复用不可变值避免编解码复制。
        if type(value) is str and value.isascii():
            # 将 value 交还调用方，作为 _redact_value 的处理结果
            return value
        # 非 ASCII 仍修复孤立 surrogate；str 子类保留原 encode 行为，不调用其 isascii。
        return value.encode("utf-8", errors="replace").decode("utf-8")
    # 根据 value is None or isinstance(value, (bool, int)) 选择对应业务分支。
    if value is None or isinstance(value, (bool, int)):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value
    # 根据 isinstance(value, float) 选择对应业务分支。
    if isinstance(value, float):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return value if math.isfinite(value) else None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return f"[{type(value).__name__}]"


# 业务意图：保留清理后的响应；超限保存 UTF-8 预览、长度和指纹，明确标记截断。
def _response_snapshot(value: Any, secrets: list[str]) -> dict[str, Any] | None:
    """保留清理后的响应；超限保存 UTF-8 预览、长度和指纹，明确标记截断。"""
    # 根据 value is None 选择对应业务分支。
    if value is None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 调用 _redact 获取 cleaned，供后续业务分支继续处理。
    cleaned = _redact(value, secrets)
    # Serialize fully after redaction: JSON escaping and depth markers remain part of the byte budget.
    serialized = json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))
    # 经 serialized.isascii 取得 ascii_only，供 _response_snapshot 后续步骤使用
    ascii_only = serialized.isascii()
    # ASCII character count equals UTF-8 byte count; an admitted snapshot needs no byte buffer or digest.
    if ascii_only and len(serialized) <= MAX_RESPONSE_BYTES:
        # 将 cleaned、serialized 交还调用方，作为 _response_snapshot 的处理结果
        return {"truncated": "[maximum depth exceeded]" in serialized, "data": cleaned}
    # Oversized evidence still hashes the complete original encoding; non-ASCII keeps byte-based sizing.
    encoded = serialized.encode("utf-8", errors="replace")
    # For oversized ASCII, slice the text directly instead of copying bytes and decoding the same prefix.
    preview = serialized[:MAX_RESPONSE_BYTES] if ascii_only else None
    # Release the full serialized text before hashing or returning the snapshot.
    del serialized
    # 根据 len(encoded) <= MAX_RESPONSE_BYTES 选择对应业务分支。
    if len(encoded) <= MAX_RESPONSE_BYTES:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"truncated": b"[maximum depth exceeded]" in encoded, "data": cleaned}
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {
        "truncated": True,
        "sanitized_bytes": len(encoded),
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "preview": preview if preview is not None else encoded[:MAX_RESPONSE_BYTES].decode("utf-8", errors="ignore"),
    }


# 业务意图：用受控错误码描述失败，禁止 str(exc) 中的 URL、请求内容或凭据流入审计。
def _error_details(exc: Exception) -> dict[str, Any]:
    """用受控错误码描述失败，禁止 str(exc) 中的 URL、请求内容或凭据流入审计。"""
    # 准备 code，作为当前流程的中间状态或输出数据。
    code = "detection_failed"
    # 准备 status，作为当前流程的中间状态或输出数据。
    status = None
    # 准备 mapped_status，作为当前流程的中间状态或输出数据。
    mapped_status = None
    # 根据 isinstance(exc, (httpx.TimeoutException, TimeoutError)) 选择对应业务分支。
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = "detection_timeout"
    # 根据 isinstance(exc, httpx.HTTPStatusError) 选择对应业务分支。
    elif isinstance(exc, httpx.HTTPStatusError):
        # 准备 (code, status)，作为当前流程的中间状态或输出数据。
        code, status = "detection_http_error", exc.response.status_code
    # 根据 isinstance(exc, httpx.RequestError) 选择对应业务分支。
    elif isinstance(exc, httpx.RequestError):
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = "detection_network_error"
    # 根据 isinstance(exc, json.JSONDecodeError) 选择对应业务分支。
    elif isinstance(exc, json.JSONDecodeError):
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = "detection_invalid_json"
    # 根据 isinstance(exc, LocalInferenceError) 选择对应业务分支。
    elif isinstance(exc, LocalInferenceError):
        # 准备 code，作为当前流程的中间状态或输出数据。
        code = exc.code if exc.code in LOCAL_ERROR_CODES else "local_detection_failed"
        # 准备 mapped_status，作为当前流程的中间状态或输出数据。
        mapped_status = exc.status_code
    # 根据 isinstance(exc, ValueError) and str(exc) in KNOWN_ERROR_CODES 选择对应业务分支。
    elif isinstance(exc, ValueError) and str(exc) in KNOWN_ERROR_CODES:
        # 调用 str 获取 code，供后续业务分支继续处理。
        code = str(exc)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"code": code, "type": type(exc).__name__, "http_status": status, "mapped_status": mapped_status}


# 业务意图：单次调用的临时数据；secrets 仅用于清理响应，不进入持久化快照。
@dataclass
class DetectionAttempt:
    """单次调用的临时数据；secrets 仅用于清理响应，不进入持久化快照。"""

    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity: dict[str, Any]
    # 准备 response，作为当前流程的中间状态或输出数据。
    response: Any = None
    # 准备 decision，作为当前流程的中间状态或输出数据。
    decision: dict[str, Any] | None = None
    # 调用 field 获取 secrets，供后续业务分支继续处理。
    secrets: list[str] = field(default_factory=list, repr=False)
    # 准备 http_status，作为当前流程的中间状态或输出数据。
    http_status: int | None = None

    # 业务意图：只收集用于清理回显的认证值，避免响应或模型输出回显认证材料。
    def use_headers(self, headers: dict[str, str]) -> None:
        """只收集用于清理回显的认证值，避免响应或模型输出回显认证材料。"""
        # 遍历 headers.items()，逐项执行当前集合的处理逻辑。
        for key, value in headers.items():
            # 根据 re.sub('[^a-z]', '', key.lower()) in SECRET_FIELDS and value 选择对应业务分支。
            if re.sub(r"[^a-z]", "", key.lower()) in SECRET_FIELDS and value:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                self.secrets.append(value)
                # 根据 value.lower().startswith(('bearer ', 'basic ')) 选择对应业务分支。
                if value.lower().startswith(("bearer ", "basic ")):
                    # 调用 append 完成当前阶段的外部交互或状态处理。
                    self.secrets.append(value.split(" ", 1)[1])


# 业务意图：每次评估独立收集所有调用证据，不参与最终动作合并。
@dataclass
class DetectionEvidence:
    """每次评估独立收集所有调用证据，不参与最终动作合并。"""

    # 调用 field 获取 attempts，供后续业务分支继续处理。
    attempts: list[dict[str, Any]] = field(default_factory=list)

    # 业务意图：完成或失败时立即固化证据，再按原样继续返回或抛出异常。
    @contextmanager
    def capture(self, source: str, policy: Any, identity: dict[str, Any]) -> Iterator[DetectionAttempt]:
        """完成或失败时立即固化证据，再按原样继续返回或抛出异常。"""
        # 调用 DetectionAttempt 获取 attempt，供后续业务分支继续处理。
        attempt = DetectionAttempt(
            {"source": source, "policy_version": getattr(policy, "active_version", None), **identity}
        )
        # 调用 perf_counter 获取 started，供后续业务分支继续处理。
        started = time.perf_counter()
        # 准备 failure，作为当前流程的中间状态或输出数据。
        failure = None
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield attempt
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 调用 _error_details 获取 failure，供后续业务分支继续处理。
            failure = _error_details(exc)
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 准备 decision，作为当前流程的中间状态或输出数据。
            decision = attempt.decision or {}
            # 根据 failure is not None and attempt.http_status is not None 选择对应业务分支。
            if failure is not None and attempt.http_status is not None:
                # 准备 failure['http_status']，作为当前流程的中间状态或输出数据。
                failure["http_status"] = attempt.http_status
            # 调用 append 完成当前阶段的外部交互或状态处理。
            self.attempts.append(
                {
                    **_redact(attempt.identity, attempt.secrets),
                    "status": "error" if failure else "success",
                    "latency_ms": max(0, int((time.perf_counter() - started) * 1000)),
                    "http_status": attempt.http_status,
                    "result": _redact(
                        {
                            "decision": decision.get("decision"),
                            "sensitive": decision.get("sensitive") if type(decision.get("sensitive")) is bool else None,
                            "severity": decision.get("severity")
                            if decision.get("severity") in ("low", "medium", "high", "critical")
                            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                            else None,
                        },
                        attempt.secrets,
                    )
                    if attempt.decision is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else None,
                    "response": _response_snapshot(attempt.response, attempt.secrets),
                    "error": failure,
                }
            )

    # 业务意图：查询配置等尚未定位到具体服务的失败，也保留来源和受控错误信息。
    def record_unattributed_error(self, source: str, policy: Any, exc: Exception) -> None:
        """查询配置等尚未定位到具体服务的失败，也保留来源和受控错误信息。"""
        # 根据 self.attempts and self.attempts[-1]['source'] == source and (self.attempts[-1]['s… 选择对应业务分支。
        if self.attempts and self.attempts[-1]["source"] == source and self.attempts[-1]["status"] == "error":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.attempts.append(
            {
                "source": source,
                "policy_version": getattr(policy, "active_version", None),
                "status": "error",
                "latency_ms": None,
                "http_status": None,
                "result": None,
                "response": None,
                "error": _error_details(exc),
            }
        )

    # 业务意图：返回带格式版本的来源明细；未执行该来源时保持 NULL。
    def for_source(self, source: str) -> dict[str, Any] | None:
        """返回带格式版本的来源明细；未执行该来源时保持 NULL。"""
        # 准备 items，作为当前流程的中间状态或输出数据。
        items = [item for item in self.attempts if item["source"] == source]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"version": 1, "attempts": items} if items else None

    # 业务意图：只使用成功的本地模型明确返回的布尔判断，不从最终动作推断。
    @property
    def llm_sensitive(self) -> bool | None:
        """只使用成功的本地模型明确返回的布尔判断，不从最终动作推断。"""
        # 遍历 reversed(self.attempts)，逐项执行当前集合的处理逻辑。
        for item in reversed(self.attempts):
            # 根据 item['source'] == 'local_llm' and item['status'] == 'success' and item['result'] 选择对应业务分支。
            if item["source"] == "local_llm" and item["status"] == "success" and item["result"]:
                # 准备 value，作为当前流程的中间状态或输出数据。
                value = item["result"]["sensitive"]
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return value if type(value) is bool else None
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None

    # 业务意图：生成有来源、服务标识、错误类型和 HTTP 状态的安全摘要。
    @property
    def error_message(self) -> str | None:
        """生成有来源、服务标识、错误类型和 HTTP 状态的安全摘要。"""
        # 准备 errors，作为当前流程的中间状态或输出数据。
        errors = [
            f"{item['source']}:{item.get('provider_id') or item.get('binding_id') or 'unknown'} "
            f"{item['error']['code']} ({item['error']['type']})"
            + (f" HTTP {item['error']['http_status']}" if item["error"]["http_status"] else "")
            for item in self.attempts
            if item["error"]
        ]
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return "; ".join(errors)[:2048] if errors else None
