"""
Production HTTP adapter for the three supported gateway protocols.

生产环境上游 HTTP 客户端。

负责凭据注入、协议请求发送、有界读体、流式中继与恢复探测。
"""

# 模块说明：实现 upstream_http 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 upstream_http 使用标准接口完成其职责
import asyncio

# 装配 AsyncGenerator, AsyncIterator, Mapping 依赖，使 upstream_http 使用标准接口完成其职责
from collections.abc import AsyncGenerator, AsyncIterator, Mapping

# Close byte iterators in their owning task when limits or cancellation interrupt reads.
from contextlib import aclosing, asynccontextmanager
from dataclasses import replace

# 装配 UTC, datetime 依赖，使 upstream_http 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 hashlib 依赖，使 upstream_http 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 upstream_http 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 upstream_http 使用标准接口完成其职责
import logging

# 装配 perf_counter 依赖，使 upstream_http 使用标准接口完成其职责
from time import perf_counter

# 装配 Any, cast 依赖，使 upstream_http 使用标准接口完成其职责
from typing import Any, cast

# 装配 urlsplit, urlunsplit 依赖，使 upstream_http 使用标准接口完成其职责
from urllib.parse import urlsplit, urlunsplit

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# HTTP 配置只提供容量和超时；共享客户端不携带账号或会话状态。
# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# Attempt events retain internal identities and decisions, never credentials, URLs or response payloads.
from app.core.request_logging import bind_request, log_event, safe_code
from app.domains.accounting.gateway import (
    StreamUsageAccumulator,
    extract_usage,
    normalize_usage,
    upstream_payload_failed,
)

# Internal adapter calls share the same Chat option checks as the public HTTP boundary.
from app.domains.accounting.gateway_payload import validate_chat_stream_options

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    ConsumptionDisposition,
    DispatchEvidence,
    GatewayAttemptState,
    RecoveryDisposition,
    RecoveryEvidence,
    UpstreamDispatchCommand,
    UpstreamDispatchError,
    UpstreamDispatchErrorCode,
)

# 复用共享边界 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.normalization import partial_counters

# 复用共享边界 app.domains.accounting.service_tier_observation，避免在本模块复制其规则
from app.domains.accounting.service_tier_observation import ServiceTierObserver

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import CredentialResolver

# 复用共享边界 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import account_health

# 复用共享边界 app.domains.supply.account_health_policy，避免在本模块复制其规则
from app.domains.supply.account_health_policy import HealthPolicy, runtime_policy

# 复用共享边界 app.domains.supply.model_identity，避免在本模块复制其规则
from app.domains.supply.model_identity import UpstreamModelIdentity, upstream_model_name

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel, ProviderModel

# 复用共享边界 app.utils.upstream_client，避免在本模块复制其规则
from app.utils.upstream_client import get_upstream_client


# 准备 _ENDPOINTS，作为当前流程的中间状态或输出数据。
_ENDPOINTS = {
    "openai_chat": "/v1/chat/completions",
    "anthropic_messages": "/v1/messages",
    "openai_responses": "/v1/responses",
}
# 准备 _SAFE_RESPONSE_HEADERS，作为当前流程的中间状态或输出数据。
_SAFE_RESPONSE_HEADERS = {
    "content-type",
    "request-id",
    "retry-after",
    "x-request-id",
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests",
    "x-quota-request-counted",
}
# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.gateway.upstream")


# 定义异步函数 _acquire_health，接收 account, provider, policy
async def _acquire_health(
    account: ProviderAccount, provider: Provider, policy: HealthPolicy | None
) -> account_health.HealthPermit:
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 account_health.acquire、account、provider、policy 交还调用方，作为 _acquire_health 的处理结果
        return await account_health.acquire(account, provider, policy)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except account_health.AccountCoolingDown:
        # 终止 _acquire_health 此条失败路径，将异常交给调用方决定后续处理
        raise UpstreamDispatchError(
            "account_cooling_down",
            disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
            retryable=True,
        ) from None


# 定义异步函数 _health_error，接收 permit, error
async def _health_error(permit: account_health.HealthPermit, error: BaseException) -> None:
    # 依据 isinstance、error、UpstreamDispatchError 区分处理路径，保证 _health_error 只执行适用分支
    if isinstance(error, UpstreamDispatchError):
        # 等待 permit.finish 完成 _health_error 此阶段的边界操作
        await permit.finish(
            status=error.upstream_status_code,
            headers=error.upstream_headers,
            error_code=error.code,
        )
    # 依据 isinstance、error、httpx.PoolTimeout 区分处理路径，保证 _health_error 只执行适用分支
    elif isinstance(error, httpx.PoolTimeout):
        # 等待 permit.finish 完成 _health_error 此阶段的边界操作
        await permit.finish()
    # 依据 isinstance、error、httpx.TransportError 区分处理路径，保证 _health_error 只执行适用分支
    elif isinstance(error, httpx.TransportError):
        # 等待 permit.finish 完成 _health_error 此阶段的边界操作
        await permit.finish(error_code="upstream_transport_failed")
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 permit.finish 完成 _health_error 此阶段的边界操作
        await permit.finish()


@asynccontextmanager
async def _attempt_observation(command: UpstreamDispatchCommand, *, phase: str) -> AsyncIterator[dict[str, Any]]:
    """Observe one existing upstream operation without changing its retry/consumption decisions."""
    # Each attempt remains separately searchable even when a later retry returns HTTP 200.
    started = perf_counter()
    # 为 _attempt_observation 固定 identity 的成员与顺序，后续处理以此集合为边界
    identity: dict[str, Any] = {
        "request_id": command.request_id,
        "enterprise_id": command.enterprise_id,
        "provider_id": command.provider_id,
        "account_id": command.provider_account_id,
        "attempt_no": command.attempt_no,
        "protocol": command.protocol,
        "phase": phase,
    }
    # 调用 bind_request 完成 _attempt_observation 此阶段的边界操作
    bind_request(request_id=command.request_id, enterprise_id=command.enterprise_id)
    # 调用 log_event 完成 _attempt_observation 此阶段的边界操作
    log_event("upstream.started", **identity)
    # 为 _attempt_observation 固定 observation 的成员与顺序，后续处理以此集合为边界
    observation: dict[str, Any] = {}
    # 保存 level 的阶段状态，供 _attempt_observation 后续判断与输出复用
    level = logging.INFO
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 observation
        yield observation
        # Receiving headers is only stream-open success, not a claim that its later body completed.
        status = observation.get("upstream_status")
        # 通过 observation.setdefault 维护 _attempt_observation 的阶段集合，使后续成员处理基于最新状态
        observation.setdefault("outcome", "failed" if status is not None and status >= 300 else "completed")
        # 依据 observation 区分处理路径，保证 _attempt_observation 只执行适用分支
        if observation["outcome"] == "failed":
            # 保存 level 的阶段状态，供 _attempt_observation 后续判断与输出复用
            level = logging.WARNING
            # 通过 observation.setdefault 维护 _attempt_observation 的阶段集合，使后续成员处理基于最新状态
            observation.setdefault("reason", "upstream_http_error")
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as exc:
        # 经 isinstance 取得 cancelled，供 _attempt_observation 后续步骤使用
        cancelled = isinstance(exc, (asyncio.CancelledError, GeneratorExit))
        # 保存 level 的阶段状态，供 _attempt_observation 后续判断与输出复用
        level = logging.INFO if cancelled else logging.WARNING
        # 通过 observation.update 维护 _attempt_observation 的阶段集合，使后续成员处理基于最新状态
        observation.update(
            outcome="cancelled" if cancelled else "failed",
            reason="upstream_cancelled" if cancelled else safe_code(getattr(exc, "code", None), type(exc).__name__),
            error_type=type(exc).__name__,
            cause_type=type(exc.__cause__).__name__ if exc.__cause__ else None,
        )
        # 依据 isinstance、exc、UpstreamDispatchError 区分处理路径，保证 _attempt_observation 只执行适用分支
        if isinstance(exc, UpstreamDispatchError):
            # 通过 observation.update 维护 _attempt_observation 的阶段集合，使后续成员处理基于最新状态
            observation.update(
                upstream_status=exc.upstream_status_code, retryable=exc.retryable, disposition=exc.disposition.value
            )
        # 终止 _attempt_observation 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # One terminal event per operation; stack logging belongs to the final request exception boundary.
        log_event(
            "upstream.finished",
            level=level,
            **identity,
            **observation,
            duration_ms=int((perf_counter() - started) * 1000),
        )


# 业务意图：过滤并浅拷贝可安全记录的响应头，避免泄露敏感头。
def _safe_response_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """
    过滤并浅拷贝可安全记录的响应头，避免泄露敏感头。

    只保留审计、限流和协议解析需要的 header；凭据、cookie 等其他响应头
    不会进入 DispatchEvidence 或日志。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {key.lower(): value for key, value in headers.items() if key.lower() in _SAFE_RESPONSE_HEADERS}


# 业务意图：Join a configured origin/base path to an allowlisted protocol endpoint.
def protocol_endpoint(base_url: str, protocol: str) -> str:
    """
    Join a configured origin/base path to an allowlisted protocol endpoint.

    按协议解析上游 endpoint 路径。
    """

    # 端点路径只允许三个已实现协议，避免配置把请求发往任意路径。
    endpoint = _ENDPOINTS.get(protocol)
    # 根据 endpoint is None 选择对应业务分支。
    if endpoint is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise UpstreamDispatchError(
            "client_protocol_unsupported",
            disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
            retryable=False,
        )
    # base URL 必须是无凭据、无 fragment 的 HTTP(S) origin。
    parsed = urlsplit(base_url.strip())
    # 根据 parsed.scheme not in {'http', 'https'} or not parsed.hostname 选择对应业务分支。
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise UpstreamDispatchError(
            "provider_base_url_invalid",
            disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
            retryable=False,
        )
    # 禁止把 provider 凭据或浏览器 fragment 带入上游请求地址。
    if parsed.username or parsed.password or parsed.fragment:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise UpstreamDispatchError(
            "provider_base_url_invalid",
            disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
            retryable=False,
        )
    # 已配置 /v1 前缀时去掉 endpoint 的重复 /v1，保持路径只有一层版本前缀。
    base_path = parsed.path.rstrip("/")
    # 根据 base_path.endswith('/v1') and endpoint.startswith('/v1/') 选择对应业务分支。
    if base_path.endswith("/v1") and endpoint.startswith("/v1/"):
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = base_path + endpoint[3:]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 准备 path，作为当前流程的中间状态或输出数据。
        path = base_path + endpoint
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def endpoint_identity(base_url: str, protocol: str) -> str:
    """Bind the actual protocol URL without persisting its configured address."""
    # 将 hashlib.sha256(…).hexdigest、hashlib.sha256、protocol_e… 交还调用方，作为 endpoint_identity 的处理结果
    return hashlib.sha256(protocol_endpoint(base_url, protocol).encode("utf-8")).hexdigest()


def verified_endpoint(base_url: str, command: UpstreamDispatchCommand) -> str:
    """Never send current credentials to a route whose endpoint changed after admission."""
    # 经 protocol_endpoint 取得 endpoint，供 verified_endpoint 后续步骤使用
    endpoint = protocol_endpoint(base_url, command.protocol)
    # 用 command.endpoint_identity、hashlib.sha256(…).hexdigest、hashlib.sh… 守住此处前置约束，不满足合法路径时立即拒绝继续
    if (
        command.endpoint_identity is not None
        and hashlib.sha256(endpoint.encode("utf-8")).hexdigest() != command.endpoint_identity
    ):
        # 终止 verified_endpoint 此条失败路径，将异常交给调用方决定后续处理
        raise UpstreamDispatchError(
            "attempt_binding_unavailable",
            disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
            retryable=True,
        )
    # 将 endpoint 交还调用方，作为 verified_endpoint 的处理结果
    return endpoint


# 业务意图：Return the exact provider payload without mutating the caller's body.
def adapt_outbound_body(
    body: Mapping[str, Any],
    *,
    protocol: str,
    provider_model_name: str,
    stream: bool = False,
) -> dict[str, Any]:
    """
    Return the exact provider payload without mutating the caller's body.

    按协议差异改写出站请求体字段（OpenAI/Anthropic/Responses）.
    """

    # Validate before copying or injecting usage so internal callers cannot coerce invalid option types.
    if protocol == "openai_chat":
        # 调用 validate_chat_stream_options 完成 adapt_outbound_body 此阶段的边界操作
        validate_chat_stream_options(body.get("stream_options"))
    # 复制 caller payload，防止路由层的原始请求体被 adapter 修改。
    adapted = dict(body)
    # 准备 adapted['model']，作为当前流程的中间状态或输出数据。
    adapted["model"] = provider_model_name
    # 调用 bool 获取 adapted['stream']，供后续业务分支继续处理。
    adapted["stream"] = bool(stream)
    # OpenAI Chat 流式请求必须声明把 usage 放进最终 SSE 事件。
    if protocol == "openai_chat" and stream:
        # Copy only a validated object; null/missing alone create an empty provider-only option object.
        raw_options = adapted.get("stream_options")
        # 保存 options 的阶段状态，供 adapt_outbound_body 后续判断与输出复用
        options = {} if raw_options is None else dict(raw_options)
        # 准备 options['include_usage']，作为当前流程的中间状态或输出数据。
        options["include_usage"] = True
        # 准备 adapted['stream_options']，作为当前流程的中间状态或输出数据。
        adapted["stream_options"] = options
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return adapted


# 业务意图：One live upstream response whose bytes and terminal usage share ownership.
def _media_type(response: httpx.Response) -> str:
    """Compare the media type without optional casing and charset parameters."""
    return str(response.headers.get("content-type", "")).partition(";")[0].strip().lower()


def _json_evidence(response: httpx.Response, raw: bytes, protocol: str) -> DispatchEvidence:
    """Classify HTTP failure and consumption independently, before allowing failover."""
    status = response.status_code
    media = _media_type(response)
    json_type = media == "application/json" or (media.startswith("application/") and media.endswith("+json"))
    try:
        # A broken media type invalidates delivery, not a parseable metering receipt.
        payload = json.loads(raw) if json_type or raw.lstrip().startswith(b"{") else None
    except (TypeError, ValueError, RecursionError):
        payload = None
    tier_observer = ServiceTierObserver(protocol)
    tier_observer.observe(payload)
    normalization = None
    if not response.is_redirect and isinstance(payload, dict):
        try:
            counters = extract_usage(payload, protocol)
            if counters is not None:
                normalization = normalize_usage(counters)
        except (TypeError, ValueError, ArithmeticError):
            pass
    partial = partial_counters(payload, protocol) if normalization is None else None
    usage_reported = bool(
        isinstance(payload, dict)
        and (
            "usage" in payload
            or any(isinstance(payload.get(key), dict) and "usage" in payload[key] for key in ("response", "message"))
        )
    )
    if normalization is not None:
        disposition = ConsumptionDisposition.USAGE_CONFIRMED
    elif response.is_success or status == 408 or status >= 500 or usage_reported:
        disposition = ConsumptionDisposition.POSSIBLY_CONSUMED
    else:
        disposition = ConsumptionDisposition.CONFIRMED_NO_USAGE
    code = None
    if 300 <= status < 400:
        code = "upstream_redirect_rejected"
    elif not response.is_success:
        code = "upstream_http_error"
    elif not json_type or not isinstance(payload, dict):
        code = "upstream_invalid_response"
    elif upstream_payload_failed(payload):
        code = "upstream_protocol_error"
    elif normalization is None:
        code = "upstream_usage_incomplete"
    return DispatchEvidence(
        payload=payload,
        service_tier_observation=tier_observer.as_dict(),
        normalization=normalization,
        first_byte_received=bool(raw),
        status_code=status,
        error_code=code,
        upstream_request_id=response.headers.get("x-request-id") or response.headers.get("request-id"),
        disposition=disposition,
        incomplete_usage=partial,
        retryable=disposition is ConsumptionDisposition.CONFIRMED_NO_USAGE and status in {409, 425, 429},
        headers=_safe_response_headers(response.headers),
        raw_body=raw if status >= 400 else None,
    )


def _wire_deadline(timeout: httpx.Timeout) -> float:
    """Each network wait spends the same monotonic budget."""
    assert timeout.read is not None
    return asyncio.get_running_loop().time() + timeout.read


def _timed_out() -> UpstreamDispatchError:
    return UpstreamDispatchError(
        "upstream_deadline_expired", disposition=ConsumptionDisposition.POSSIBLY_CONSUMED, retryable=False
    )


class ProductionHttpByteStream:
    """
    One live upstream response whose bytes and terminal usage share ownership.

    生产 HTTP 上游字节流，承载 SSE 中继与证据收集。
    """

    # 业务意图：包装 httpx 流式响应与累计用量/证据缓冲。
    def __init__(
        self,
        *,
        response: httpx.Response,
        protocol: str,
        max_response_bytes: int,
        sent_at: float | None = None,
        deadline: float | None = None,
    ) -> None:
        """
        包装 httpx 流式响应与累计用量/证据缓冲。

        字节流和累计器共享同一生命周期；只有完整读完并关闭后，终态证据才可提交。
        """
        # 准备 self._response，作为当前流程的中间状态或输出数据。
        self._response = response
        # 保存 self._sent_at 的阶段状态，供 __init__ 后续判断与输出复用
        self._sent_at = sent_at
        self._deadline = deadline
        # 准备 self._max_response_bytes，作为当前流程的中间状态或输出数据。
        self._max_response_bytes = max_response_bytes
        # 调用 StreamUsageAccumulator 获取 self._accumulator，供后续业务分支继续处理。
        self._accumulator = StreamUsageAccumulator(
            protocol,
        )
        # 准备 self._size，作为当前流程的中间状态或输出数据。
        self._size = 0
        # 准备 self._completed，作为当前流程的中间状态或输出数据。
        self._completed = False
        # 准备 self._closed，作为当前流程的中间状态或输出数据。
        self._closed = False
        # 准备 self.first_byte_received，作为当前流程的中间状态或输出数据。
        self.first_byte_received = False
        # 保存 self._health 的阶段状态，供 __init__ 后续判断与输出复用
        self._health: account_health.HealthPermit | None = None

    # 业务意图：迭代上游字节；维护 first_byte 与原始缓冲边界。
    async def iter_bytes(self):
        """迭代上游字节；维护 first_byte 与原始缓冲边界。"""
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 把资源使用限定在 aclosing(self._iter_bytes()) 内，退出时交还上下文管理器收尾
            async with aclosing(self._iter_bytes()) as chunks:
                # 逐轮处理 chunks，使 iter_bytes 按声明的范围推进
                async for chunk in chunks:
                    # 向调用方逐项交付 chunk
                    yield chunk
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException as error:
            # 依据 self._health 区分处理路径，保证 iter_bytes 只执行适用分支
            if self._health is not None:
                # 等待 _health_error 完成 iter_bytes 此阶段的边界操作
                await _health_error(self._health, error)
            # 终止 iter_bytes 此条失败路径，将异常交给调用方决定后续处理
            raise

    # 定义异步函数 _iter_bytes，接收 self
    async def _iter_bytes(self):
        # 每个 chunk 同时经过大小限制、首字节标记和 SSE 用量累计器。
        iterator = self._response.aiter_bytes().__aiter__()
        while True:
            try:
                # Do not leave a cancellation scope active while yielding to the client.
                async with asyncio.timeout_at(self._deadline):
                    if self._deadline is not None and asyncio.get_running_loop().time() >= self._deadline:
                        raise TimeoutError
                    chunk = await anext(iterator)
            except StopAsyncIteration:
                break
            except (TimeoutError, httpx.ReadTimeout) as exc:
                error = _timed_out()
                # A terminal usage frame may arrive before a stalled EOF.
                if self._accumulator.has_completed_response:
                    self._completed = True
                    error.evidence = self.evidence()
                await self.aclose()
                raise error from exc
            # 调用 len 获取 self._size，供后续业务分支继续处理。
            self._size += len(chunk)
            # 超出硬上限立即中止，避免恶意/异常响应耗尽内存。
            if self._size > self._max_response_bytes:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise UpstreamDispatchError(
                    "upstream_response_too_large",
                    disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
                    retryable=False,
                )
            # 空 chunk 不代表 provider 已经开始输出，因此不改变 first_byte。
            if chunk:
                # 准备 self.first_byte_received，作为当前流程的中间状态或输出数据。
                self.first_byte_received = True
                # 调用 feed 完成当前阶段的外部交互或状态处理。
                self._accumulator.feed(chunk)
            # 执行当前表达式，保持其副作用和初始化时序。
            yield chunk
        # 只有底层迭代自然结束才允许调用 evidence() 进行终态解析。
        # Only natural exhaustion marks EOF; disconnect and parser failure never do.
        performance.mark("upstream.eof")
        # 保存 self._completed 的阶段状态，供 _iter_bytes 后续判断与输出复用
        self._completed = True

    # 业务意图：根据已读字节/SSE 解析结果构造 DispatchEvidence。
    def evidence(self) -> DispatchEvidence:
        """根据已读字节/SSE 解析结果构造 DispatchEvidence。"""
        # 未完整读取时无法区分无 usage 与中途断流，禁止提前结算。
        if not self._completed:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("stream evidence is unavailable before completion")
        # 调用 finish 获取 normalization，供后续业务分支继续处理。
        normalization = self._accumulator.finish()
        # usage、已收到首字节、完全无输出分别对应三种消费责任状态。
        disposition = (
            ConsumptionDisposition.USAGE_CONFIRMED
            if normalization is not None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else ConsumptionDisposition.POSSIBLY_CONSUMED
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return DispatchEvidence(
            payload=self._accumulator.payload,
            error_code=(
                "upstream_protocol_error"
                if self._accumulator.has_upstream_error
                else "upstream_usage_incomplete"
                if normalization is None
                else None
            ),
            incomplete_usage=self._accumulator.incomplete_usage if normalization is None else None,
            ttft_ms=(
                max(0.0, self._accumulator.first_content_at - self._sent_at) * 1000
                if self._accumulator.first_content_at is not None and self._sent_at is not None
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None
            ),
            service_tier_observation=self._accumulator.service_tier_observer.as_dict(),
            normalization=normalization,
            first_byte_received=self.first_byte_received,
            status_code=self._response.status_code,
            upstream_request_id=(
                self._response.headers.get("x-request-id") or self._response.headers.get("request-id")
            ),
            disposition=disposition,
            retryable=False,
            headers=_safe_response_headers(self._response.headers),
        )

    # 业务意图：关闭底层 HTTP 流。
    async def aclose(self) -> None:
        """关闭底层 HTTP 流。"""
        # 关闭可能由正常结束和异常清理路径重复触发，因此必须幂等。
        if self._closed:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return
        # 准备 self._closed，作为当前流程的中间状态或输出数据。
        self._closed = True
        # 每条流仅关闭自己的响应并归还连接，不能关闭 worker 的共享客户端。
        try:
            # 完成 self._response.aclose 的资源收尾，避免 aclose 结束后继续占用该资源
            await self._response.aclose()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 依据 self._health 区分处理路径，保证 aclose 只执行适用分支
            if self._health is not None:
                # Require both HTTP EOF and protocol completion; a valid response may omit usage.
                successful = False
                # 依据 self._completed 区分处理路径，保证 aclose 只执行适用分支
                if self._completed:
                    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                    try:
                        # 调用 self._accumulator.finish 完成 aclose 此阶段的边界操作
                        self._accumulator.finish()
                        # 保存 successful 的阶段状态，供 aclose 后续判断与输出复用
                        successful = (
                            self._accumulator.has_completed_response
                            and self._accumulator.usage is not None
                            and not self._accumulator.has_upstream_error
                            and self._accumulator.payload is not None
                        )
                    # 捕获此处列出的异常，按该分支的规则处理失败
                    except Exception:
                        # 此分支无需额外操作，保留合法的空语句体
                        pass
                # 等待 self._health.finish 完成 aclose 此阶段的边界操作
                await self._health.finish(status=self._response.status_code, successful=successful)


# 业务意图：Load frozen bindings and perform one redirect-free, size-bounded dispatch.
class ProductionHttpUpstream:
    """
    Load frozen bindings and perform one redirect-free, size-bounded dispatch.

    生产 HTTP 上游端口：鉴权装配、派发、取消与恢复探测。
    """

    # 业务意图：注入 session 工厂与凭据解析器。
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        credential_resolver: CredentialResolver,
        *,
        max_response_bytes: int | None = None,
        # 测试可显式借用客户端；生产请求延迟读取 lifespan 持有的同一个池。
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """注入 session 工厂与凭据解析器。"""
        # 生产默认取启动配置，测试与显式调用可继续单独指定响应上限。
        if max_response_bytes is None:
            # 保存 max_response_bytes 的阶段状态，供 __init__ 后续判断与输出复用
            max_response_bytes = settings.UPSTREAM_HTTP_MAX_RESPONSE_BYTES
        # 响应体上限为正数，避免配置错误导致所有响应都立即失败或无限制读取。
        if max_response_bytes <= 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("max_response_bytes must be positive")
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 准备 self._credential_resolver，作为当前流程的中间状态或输出数据。
        self._credential_resolver = credential_resolver
        # 准备 self._max_response_bytes，作为当前流程的中间状态或输出数据。
        self._max_response_bytes = max_response_bytes
        # 适配器不拥有客户端，恢复巡检仅调用 cancel/recover 时也无需创建 HTTP 资源。
        self._client = client

    def _request_timeout(self, command: UpstreamDispatchCommand, *, request_timeout_ms: int) -> httpx.Timeout:
        """合并供应商配置、部署范围与调用方显式 deadline，保持各 I/O 阶段独立。"""
        # 毫秒只在供应商边界转换一次；配置范围和剩余预算均不能被客户端默认值覆盖。
        timeout_seconds = max(
            settings.UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT,
            min(request_timeout_ms / 1000, settings.UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT),
        )
        # 经 BinOp.total_seconds 取得 remaining，供 _request_timeout 后续步骤使用
        remaining = (command.deadline - datetime.now(UTC)).total_seconds()
        # 用 remaining 守住此处前置约束，不满足合法路径时立即拒绝继续
        if remaining <= 0:
            # 未到网络边界，沿用明确无消费与可重试语义。
            raise UpstreamDispatchError(
                "upstream_deadline_expired",
                disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                retryable=True,
            )
        # 经 min 取得 timeout_seconds，供 _request_timeout 后续步骤使用
        timeout_seconds = min(timeout_seconds, remaining)
        # 将 httpx.Timeout、timeout_seconds、min、settings.UPSTREAM_H… 交还调用方，作为 _request_timeout 的处理结果
        return httpx.Timeout(
            timeout_seconds,
            connect=min(settings.UPSTREAM_HTTP_CONNECT_TIMEOUT, timeout_seconds),
            pool=min(settings.UPSTREAM_HTTP_POOL_TIMEOUT, timeout_seconds),
        )

    # 业务意图：向上游发起一次 HTTP 派发（流式或非流式），解析 usage 或返回字节流。
    async def dispatch(self, command: UpstreamDispatchCommand) -> DispatchEvidence:
        """Observe one full HTTP attempt while preserving its existing evidence and errors."""
        # 把资源使用限定在 _attempt_observation(command, phase='response') 内，退出时交还上下文管理器收尾
        async with _attempt_observation(command, phase="response") as observation:
            # 异步调用完成后保留 result，供 dispatch 后续步骤使用
            result = await self._dispatch(command)
            # 通过 observation.update 维护 dispatch 的阶段集合，使后续成员处理基于最新状态
            observation.update(
                upstream_status=result.status_code,
                upstream_request_id=result.upstream_request_id,
                retryable=result.retryable,
                disposition=result.disposition.value,
            )
            # 依据 result.error_code 区分处理路径，保证 dispatch 只执行适用分支
            if result.error_code:
                # 保存 observation['reason'] 的阶段状态，供 dispatch 后续判断与输出复用
                observation["reason"] = result.error_code
            # An explicit provider error inside HTTP 200 still needs a failed diagnostic, without changing billing.
            detail = result.payload.get("error") if isinstance(result.payload, dict) else None
            # 依据 detail 区分处理路径，保证 dispatch 只执行适用分支
            if detail is not None:
                # 保存 observation['outcome'] 的阶段状态，供 dispatch 后续判断与输出复用
                observation["outcome"] = "failed"
                # 经 safe_code 取得 observation['reason']，供 dispatch 后续步骤使用
                observation["reason"] = safe_code(
                    (detail.get("code") or detail.get("type")) if isinstance(detail, dict) else None,
                    "upstream_response_error",
                )
            # 将 result 交还调用方，作为 dispatch 的处理结果
            return result

    async def _dispatch(self, command: UpstreamDispatchCommand) -> DispatchEvidence:
        """向上游发起一次 HTTP 派发（流式或非流式），解析 usage 或返回字节流。"""
        # 先加载冻结绑定，后续 URL、model、credential 都必须来自同一组记录。
        provider, account, provider_model, credential, policy = await self._load_binding(command)
        # 异步调用完成后保留 permit，供 _dispatch 后续步骤使用
        permit = await _acquire_health(account, provider, policy)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 异步调用完成后保留 result，供 _dispatch 后续步骤使用
            result = await self._dispatch_bound(command, provider, account, provider_model, credential)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException as error:
            # 等待 _health_error 完成 _dispatch 此阶段的边界操作
            await _health_error(permit, error)
            # 终止 _dispatch 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 等待 permit.finish 完成 _dispatch 此阶段的边界操作
        await permit.finish(
            status=result.status_code,
            headers=result.headers,
            successful=(
                result.status_code is not None
                and 200 <= result.status_code < 300
                and result.error_code is None
                and isinstance(result.payload, dict)
                and not upstream_payload_failed(result.payload)
            ),
        )
        # 将 result 交还调用方，作为 _dispatch 的处理结果
        return result

    # 定义异步函数 _dispatch_bound，接收 self, command, provider, account, provider_model, cred…
    async def _dispatch_bound(
        self,
        command: UpstreamDispatchCommand,
        provider: Provider,
        account: ProviderAccount,
        provider_model: UpstreamModelIdentity,
        credential: Any,
    ) -> DispatchEvidence:
        # 调用 protocol_endpoint 获取 endpoint，供后续业务分支继续处理。
        endpoint = verified_endpoint(account.base_url or provider.api_base_url, command)
        # 非流式派发要求 provider 返回完整 JSON，便于一次性提取 usage。
        body = adapt_outbound_body(
            command.outbound_body,
            protocol=command.protocol,
            provider_model_name=provider_model.model_name,
            stream=False,
        )
        # 准备 headers，作为当前流程的中间状态或输出数据。
        headers = {
            "accept": "application/json",
            "content-type": "application/json",
            "idempotency-key": command.upstream_idempotency_key,
            **dict(command.protocol_headers),
            **dict(credential.headers),
        }
        # 根据 provider.builtin_provider_code == 'opencode_go' 选择对应业务分支。
        if provider.builtin_provider_code == "opencode_go":
            # 复用共享边界 app.domains.accounting.client_context，避免在本模块复制其规则
            from app.domains.accounting.client_context import coding_client_headers

            # 调用 update 完成当前阶段的外部交互或状态处理。
            headers.update(
                coding_client_headers(
                    enterprise_id=command.enterprise_id,
                    request_id=command.request_id,
                    coding_session=command.coding_session,
                )
            )
        # Anthropic 的版本头由 provider adapter 配置决定，不能把内部字段发送到上游 body。
        if command.protocol == "anthropic_messages":
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            body.pop("anthropic_version", None)
            # 调用 str 获取 headers['anthropic-version']，供后续业务分支继续处理。
            headers["anthropic-version"] = str((provider.adapter_config or {}).get("anthropic_version", "2023-06-01"))
        # 普通与流式请求共用同一预算计算，避免两条路径的配置发生漂移。
        timeout = self._request_timeout(command, request_timeout_ms=provider.request_timeout_ms)
        # 保存 client 的阶段状态，供 _dispatch_bound 后续判断与输出复用
        client = self._client if self._client is not None else get_upstream_client()
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 禁止自动重定向，避免凭据被带到未验证的目标；同时限制连接池规模。
            async with (
                asyncio.timeout_at(_wire_deadline(timeout)),
                client.stream(
                    "POST",
                    endpoint,
                    headers=headers,
                    params=dict(credential.query),
                    json=body,
                    timeout=timeout,
                    follow_redirects=False,
                ) as response,
            ):
                # 有界读体结束或失败均由响应上下文归还连接，客户端继续供其他请求使用。
                raw = await self._bounded_read(response)
        except TimeoutError as error:
            raise _timed_out() from error
        except httpx.PoolTimeout as error:
            # 尚未取得连接，确认未发送；本地饱和不允许触发换号或粘性改绑。
            raise UpstreamDispatchError(
                "upstream_pool_busy",
                disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                retryable=False,
            ) from error
        # 连接失败仍允许按原策略换号重试，与本地池饱和区分。
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise UpstreamDispatchError(
                "upstream_connect_failed",
                disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                retryable=True,
            ) from error
        # 已建立连接但响应中断，可能已消费，禁止无条件重试。
        except (httpx.ReadError, httpx.ReadTimeout, httpx.RemoteProtocolError) as error:
            # 仅记录异常类别和内部身份，排查传输故障时不暴露凭据、URL、正文或异常消息。
            logger.warning(
                "upstream_response_lost streaming=false request_id=%s provider_id=%s error_type=%s",
                command.request_id,
                command.provider_id,
                type(error).__name__,
            )
            # 显式终止当前流程并向上层传递可识别的错误。
            raise UpstreamDispatchError(
                "upstream_response_lost",
                disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
                retryable=False,
            ) from error
        # 写请求状态不确定，同样保留可能已消费的责任。
        except (httpx.WriteError, httpx.WriteTimeout) as error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise UpstreamDispatchError(
                "upstream_write_indeterminate",
                disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
                retryable=False,
            ) from error
        # 其他 HTTP transport 异常统一映射为不可安全重试的 transport failure。
        except httpx.HTTPError as error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise UpstreamDispatchError(
                "upstream_transport_failed",
                disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
                retryable=False,
            ) from error

        # 仅保留协议状态、限流和追踪所需的安全响应头。
        return _json_evidence(response, raw, command.protocol)

    async def open_stream(self, command: UpstreamDispatchCommand) -> ProductionHttpByteStream:
        """Record opening success/failure; the request observer owns actual stream completion."""
        # 把资源使用限定在 _attempt_observation(command, phase='stream_open') 内，退出时交还上下文管理器收尾
        async with _attempt_observation(command, phase="stream_open") as observation:
            # 异步调用完成后保留 stream，供 open_stream 后续步骤使用
            stream = await self._open_stream(command)
            # 通过 observation.update 维护 open_stream 的阶段集合，使后续成员处理基于最新状态
            observation.update(
                upstream_status=stream._response.status_code,
                upstream_request_id=stream._response.headers.get("x-request-id")
                or stream._response.headers.get("request-id"),
            )
            # 将 stream 交还调用方，作为 open_stream 的处理结果
            return stream

    async def _open_stream(self, command: UpstreamDispatchCommand) -> ProductionHttpByteStream:
        """
        Open a redirect-free live SSE response after loading frozen bindings.

        打开上游流式 HTTP 响应并包装为字节流。
        """

        # 流式请求同样先加载冻结绑定，确保 endpoint/model/credential 不发生漂移。
        provider, account, provider_model, credential, policy = await self._load_binding(command)
        # 异步调用完成后保留 permit，供 _open_stream 后续步骤使用
        permit = await _acquire_health(account, provider, policy)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 异步调用完成后保留 stream，供 _open_stream 后续步骤使用
            stream = await self._open_stream_bound(command, provider, account, provider_model, credential)
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException as error:
            # 等待 _health_error 完成 _open_stream 此阶段的边界操作
            await _health_error(permit, error)
            # 终止 _open_stream 此条失败路径，将异常交给调用方决定后续处理
            raise
        # The stream now owns the probe and completes its observation on EOF/error/close.
        stream._health = permit
        # 将 stream 交还调用方，作为 _open_stream 的处理结果
        return stream

    # 定义异步函数 _open_stream_bound，接收 self, command, provider, account, provider_model, cred…
    async def _open_stream_bound(
        self,
        command: UpstreamDispatchCommand,
        provider: Provider,
        account: ProviderAccount,
        provider_model: UpstreamModelIdentity,
        credential: Any,
    ) -> ProductionHttpByteStream:
        # 调用 protocol_endpoint 获取 endpoint，供后续业务分支继续处理。
        endpoint = verified_endpoint(account.base_url or provider.api_base_url, command)
        # 流式 body 保留客户端 stream=true，由 byte stream 负责后续 usage 累计。
        body = adapt_outbound_body(
            command.outbound_body,
            protocol=command.protocol,
            provider_model_name=provider_model.model_name,
            stream=True,
        )
        # 准备 headers，作为当前流程的中间状态或输出数据。
        headers = {
            "accept": "text/event-stream",
            "content-type": "application/json",
            "idempotency-key": command.upstream_idempotency_key,
            **dict(command.protocol_headers),
            **dict(credential.headers),
        }
        # 根据 provider.builtin_provider_code == 'opencode_go' 选择对应业务分支。
        if provider.builtin_provider_code == "opencode_go":
            # 复用共享边界 app.domains.accounting.client_context，避免在本模块复制其规则
            from app.domains.accounting.client_context import coding_client_headers

            # 调用 update 完成当前阶段的外部交互或状态处理。
            headers.update(
                coding_client_headers(
                    enterprise_id=command.enterprise_id,
                    request_id=command.request_id,
                    coding_session=command.coding_session,
                )
            )
        # Anthropic 版本从 adapter 配置注入 header，不把兼容字段发送给 provider。
        if command.protocol == "anthropic_messages":
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            body.pop("anthropic_version", None)
            # 调用 str 获取 headers['anthropic-version']，供后续业务分支继续处理。
            headers["anthropic-version"] = str((provider.adapter_config or {}).get("anthropic_version", "2023-06-01"))
        # 流式读取继续使用每次 I/O 超时，不新增整条流的强制总时长限制。
        timeout = self._request_timeout(command, request_timeout_ms=provider.request_timeout_ms)
        # 借用 worker 共享客户端，所有可变身份与超时仅附着于这一次请求。
        client = self._client if self._client is not None else get_upstream_client()
        # 保存 response 的阶段状态，供 _open_stream_bound 后续判断与输出复用
        response: httpx.Response | None = None
        # 保存 handed_off 的阶段状态，供 _open_stream_bound 后续判断与输出复用
        handed_off = False
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 调用 build_request 获取 outbound，供后续业务分支继续处理。
            outbound = client.build_request(
                "POST",
                endpoint,
                headers=headers,
                params=dict(credential.query),
                json=body,
                timeout=timeout,
            )
            # 调用 send 获取 response，供后续业务分支继续处理。
            sent_at = perf_counter()
            # 异步调用完成后保留 response，供 _open_stream_bound 后续步骤使用
            deadline = _wire_deadline(timeout)
            async with asyncio.timeout_at(deadline):
                response = await client.send(outbound, stream=True, follow_redirects=False)
                media = _media_type(response)
                if not response.is_success or media != "text/event-stream":
                    raw = await self._bounded_read(response)
                    evidence = _json_evidence(response, raw, command.protocol)
                    if response.is_success:
                        evidence = replace(evidence, error_code="upstream_invalid_response")
                    raise UpstreamDispatchError(
                        UpstreamDispatchErrorCode.UPSTREAM_HTTP_ERROR
                        if not response.is_success
                        else "upstream_invalid_response",
                        disposition=evidence.disposition,
                        retryable=evidence.retryable,
                        upstream_status_code=response.status_code if not response.is_success else 502,
                        upstream_body=raw if response.status_code >= 400 else b"",
                        upstream_headers=evidence.headers,
                        evidence=evidence,
                    )
            stream = ProductionHttpByteStream(
                response=response,
                protocol=command.protocol,
                max_response_bytes=self._max_response_bytes,
                sent_at=sent_at,
                deadline=deadline,
            )
            handed_off = True
            # 将 stream 交还调用方，作为 _open_stream_bound 的处理结果
            return stream
        except TimeoutError as error:
            raise _timed_out() from error
        except httpx.PoolTimeout as error:
            # 尚未取得连接，确认未发送；本地饱和不允许触发换号或粘性改绑。
            raise UpstreamDispatchError(
                "upstream_pool_busy",
                disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                retryable=False,
            ) from error
        # 连接失败仍允许按原策略换号重试，与本地池饱和区分。
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise UpstreamDispatchError(
                "upstream_connect_failed",
                disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                retryable=True,
            ) from error
        # 流建立后读取失败可能已经消费，不能自动声称未消费。
        except (httpx.ReadError, httpx.ReadTimeout, httpx.RemoteProtocolError) as error:
            # 开流失败按白名单记录诊断信息，仍保留可能已消费且不可自动重试的原语义。
            logger.warning(
                "upstream_response_lost streaming=true request_id=%s provider_id=%s error_type=%s",
                command.request_id,
                command.provider_id,
                type(error).__name__,
            )
            # 显式终止当前流程并向上层传递可识别的错误。
            raise UpstreamDispatchError(
                "upstream_response_lost",
                disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
                retryable=False,
            ) from error
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 非 2xx、配额观察失败和取消均释放已取得的响应；成功时由流包装器接管。
            if response is not None and not handed_off:
                # 完成 response.aclose 的资源收尾，避免 _open_stream_bound 结束后继续占用该资源
                await response.aclose()

    # 业务意图：尽力取消上游请求（best-effort，不保证已消费回滚）。
    async def cancel(self, attempt: GatewayAttemptState) -> RecoveryEvidence:
        """
        尽力取消上游请求（best-effort，不保证已消费回滚）。

        当前支持的 provider API 没有统一的取消/查询端点，因此只能保留未知责任，
        不能伪造“已回滚”结论。
        """
        # 没有可移植的取消 API 时，unknown 比错误地确认未消费更安全。
        return RecoveryEvidence(RecoveryDisposition.UNKNOWN)

    # 业务意图：基于绑定与幂等键探测上游是否已有终态，辅助 unknown 恢复。
    async def recover(self, attempt: GatewayAttemptState) -> RecoveryEvidence:
        """
        基于绑定与幂等键探测上游是否已有终态，辅助 unknown 恢复。

        当前 provider 适配器尚未提供统一的终态查询协议，因此返回 unknown，
        由恢复 worker 保持原责任并等待后续人工或适配器扩展。
        """
        # 不能从缺少查询证据推导 confirmed no usage。
        return RecoveryEvidence(RecoveryDisposition.UNKNOWN)

    # 业务意图：从 DB 加载账户/端点绑定与路由元数据。
    async def _load_binding(
        self, command: UpstreamDispatchCommand
    ) -> tuple[Provider, ProviderAccount, UpstreamModelIdentity, Any, HealthPolicy | None]:
        """从 DB 加载账户/端点绑定与路由元数据。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with self._session_factory() as session:
            # 派发前用一次实时 JOIN 重查完整绑定；不复用选路缓存中的启停或归属状态。
            binding = (
                await session.execute(
                    select(Provider, ProviderAccount, ProviderModel, ProviderAccountModel, Enterprise.config)
                    .select_from(ProviderAccountModel)
                    .join(ProviderAccount, ProviderAccount.id == ProviderAccountModel.provider_account_id)
                    .join(ProviderModel, ProviderModel.id == ProviderAccountModel.provider_model_id)
                    .join(Provider, Provider.id == ProviderAccount.provider_id)
                    .join(Enterprise, Enterprise.id == ProviderAccount.enterprise_id)
                    .where(
                        Provider.id == command.provider_id,
                        ProviderAccountModel.provider_account_id == command.provider_account_id,
                        ProviderAccountModel.provider_model_id == command.provider_model_id,
                        ProviderAccountModel.is_active.is_(True),
                    )
                )
            ).one_or_none()
            # 缺失任何关联即拒绝派发，凭据读取与网络请求均不得发生。
            if binding is None:
                # 终止 _load_binding 此条失败路径，将异常交给调用方决定后续处理
                raise UpstreamDispatchError(
                    "attempt_binding_unavailable",
                    disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                    retryable=True,
                )
            # 保存 (provider, account, provider_model, capability, enterp… 的阶段状态，供 _load_binding 后续判断与输出复用
            provider, account, provider_model, capability, enterprise_config = binding
            # 任一记录缺失、停用、越界或 scope 不匹配，都不能继续发出 provider 请求。
            if (
                provider.status != "active"
                or account.manual_status != "enabled"
                or account.provider_id != provider.id
                or provider_model.provider_id != provider.id
                or provider.scope_key != command.provider_scope_key
                or account.scope_key != command.account_scope_key
                or capability.is_manually_disabled
                or capability.discovery_status != "available"
                or not provider_model.is_active
                or provider_model.availability_status != "available"
                or not capability.remote_model_id.strip()
                or upstream_model_name(capability) != command.outbound_body.get("model")
            ):
                # 显式终止当前流程并向上层传递可识别的错误。
                raise UpstreamDispatchError(
                    "attempt_binding_unavailable",
                    disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                    retryable=True,
                )

            # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
            from app.domains.supply.collection_candidates import validate_frozen_collection_candidate

            # 经 dict 取得 source，供 _load_binding 后续步骤使用
            source = dict(command.source_snapshot)
            # 保存 source['protocol'] 的阶段状态，供 _load_binding 后续判断与输出复用
            source["protocol"] = command.protocol
            # 保存 source['provider_account_id'] 的阶段状态，供 _load_binding 后续判断与输出复用
            source["provider_account_id"] = command.provider_account_id
            # 保存 source['provider_model_id'] 的阶段状态，供 _load_binding 后续判断与输出复用
            source["provider_model_id"] = command.provider_model_id
            # 保存 source['provider_id'] 的阶段状态，供 _load_binding 后续判断与输出复用
            source["provider_id"] = command.provider_id
            # 经 command.outbound_body.get 取得 source['provider_model_name']，供 _load_binding 后续步骤使用
            source["provider_model_name"] = command.outbound_body.get("model")
            # 经 source.get 取得 source['endpoint_identity']，供 _load_binding 后续步骤使用
            source["endpoint_identity"] = source.get("binding_endpoint_identity")
            # 用 validate_frozen_collection_candidate、session、command.enterprise_… 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not await validate_frozen_collection_candidate(
                session,
                enterprise_id=command.enterprise_id,
                collection_id=command.served_collection_id,
                candidate=source,
            ):
                # 终止 _load_binding 此条失败路径，将异常交给调用方决定后续处理
                raise UpstreamDispatchError(
                    "collection_source_revoked", disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE, retryable=True
                )
            # 依据 command.credential_identity 区分处理路径，保证 _load_binding 只执行适用分支
            if command.credential_identity is not None:
                # 复用共享边界 app.domains.accounting.response_affinity，避免在本模块复制其规则
                from app.domains.accounting.response_affinity import credential_identity

                # 用 command.credential_identity、credential_identity、session、account 守住此处前置约束，不满足合法路径时立即拒绝继续
                if await credential_identity(session, account) != command.credential_identity:
                    # 终止 _load_binding 此条失败路径，将异常交给调用方决定后续处理
                    raise UpstreamDispatchError(
                        "response_route_unavailable",
                        disposition=ConsumptionDisposition.CONFIRMED_NO_USAGE,
                        retryable=False,
                    )
            # 凭据解析仍绑定当前 enterprise，避免跨租户读取 secret。
            credential = await self._credential_resolver.material(
                session,
                account=account,
                provider=provider,
                enterprise_id=command.enterprise_id,
            )
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return (
                provider,
                account,
                UpstreamModelIdentity(provider_model.id, upstream_model_name(capability)),
                credential,
                runtime_policy(enterprise_config),
            )

    # 业务意图：有界读取响应体，防止超大 body 撑爆内存。
    async def _bounded_read(self, response: httpx.Response) -> bytes:
        """有界读取响应体，防止超大 body 撑爆内存。"""
        # 准备 chunks，作为当前流程的中间状态或输出数据。
        chunks: list[bytes] = []
        # 准备 size，作为当前流程的中间状态或输出数据。
        size = 0
        # HTTPX implements an async generator but annotates it as AsyncIterator; expose its actual aclose contract.
        async with aclosing(cast(AsyncGenerator[bytes, None], response.aiter_bytes())) as stream:
            # 逐轮处理 stream，使 _bounded_read 按声明的范围推进
            async for chunk in stream:
                # Check before retaining data; preserve the existing consumption classification.
                size += len(chunk)
                # 用 size、self._max_response_bytes 守住此处前置约束，不满足合法路径时立即拒绝继续
                if size > self._max_response_bytes:
                    # 终止 _bounded_read 此条失败路径，将异常交给调用方决定后续处理
                    raise UpstreamDispatchError(
                        "upstream_response_too_large",
                        disposition=ConsumptionDisposition.POSSIBLY_CONSUMED,
                        retryable=False,
                    )
                # Only bounded response content reaches normalization.
                chunks.append(chunk)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return b"".join(chunks)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "ProductionHttpByteStream",
    "ProductionHttpUpstream",
    "adapt_outbound_body",
    "protocol_endpoint",
]
