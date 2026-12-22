"""
Production admission preflight and versioned routing resolution.

网关准入控制：模型路由解析与额度预冻结。

位于鉴权之后、上游转发之前，产出后续 attempt 共用的冻结上下文。
"""

# 模块说明：实现 gateway_admission 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 Iterable 依赖，使 gateway_admission 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 dataclass 依赖，使 gateway_admission 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 UTC, datetime, timedelta 依赖，使 gateway_admission 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 hashlib 依赖，使 gateway_admission 使用标准接口完成其职责
import hashlib

# 装配 json 依赖，使 gateway_admission 使用标准接口完成其职责
import json

# 装配 Any, cast 依赖，使 gateway_admission 使用标准接口完成其职责
from typing import Any, cast

# 装配 unicodedata 依赖，使 gateway_admission 使用标准接口完成其职责
import unicodedata

# 装配 uuid4 依赖，使 gateway_admission 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 网关各入口共享部署配置；不改变已持久化的请求或租约事实。
# Optional timing retains only fixed labels and identifier digests.
from app.core import performance

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    ALIAS_NORMALIZATION_VERSION,
    AccountingScope,
    CollectionAliasIdentity,
    ModelCollectionIdentity,
)

# 复用共享边界 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError, estimate_tokens

# 所有网关入口共用用户限额的后端故障与限额耗尽语义。
from app.domains.accounting.gateway_limits import acquire_user_limit

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    AdmissionCommand,
    AdmissionContext,
    GatewayAdmissionPricing,
    GatewayRequestState,
    RequestIdentity,
    request_payload_hash,
)

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest

# 复用共享边界 app.domains.accounting.rate_resolver，避免在本模块复制其规则
from app.domains.accounting.rate_resolver import (
    SqlAlchemyRateCatalogSource,
    normalize_model_alias,
    normalize_service_tier,
)

# Published policy DTOs may be shared; every dynamic candidate query below remains request-local.
from app.domains.accounting.service_tier_policy import parse_client_tier

# 复用共享边界 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit

# 复用共享边界 app.domains.integrations.content_safety，避免在本模块复制其规则
from app.domains.integrations.content_safety import ContentSafetyRejectedError, validate_content

# Licensing failures stay in the gateway error envelope and use the same policy as management actions.
from app.domains.platform.licensing_crypto import LicensingError

# 复用共享边界 app.domains.platform.services.licensing_enforcement，避免在本模块复制其规则
from app.domains.platform.services.licensing_enforcement import require_model_inference

# Role and enterprise authorization still come from the existing gateway dependencies.
from app.domains.platform.services.security_service import SecurityService

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import AuthenticatedAccessKey, DomainRuntimeError

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    Provider,
    RoutingPolicy,
)

# 复用共享边界 app.domains.supply.protocols，避免在本模块复制其规则
from app.domains.supply.protocols import supported_client_protocols

# 复用共享边界 app.domains.supply.provider_registry，避免在本模块复制其规则
from app.domains.supply.provider_registry import (
    ProviderCapability,
    descriptor_for_provider,
)

# 复用共享边界 app.domains.supply.routing_service，避免在本模块复制其规则
from app.domains.supply.routing_service import RoutingPolicyLike, evaluate_policies


# 准备 _PROTOCOLS，作为当前流程的中间状态或输出数据。
_PROTOCOLS = {"openai_chat", "anthropic_messages", "openai_responses"}


# 业务意图：把时间值转换为带 UTC 时区的 ``datetime``。
def _utc(value: datetime) -> datetime:
    """把时间值转换为带 UTC 时区的 ``datetime``。

    Args:
        value: 待规范化的时间值；无时区值按 UTC 解释。

    Returns:
        带 UTC 时区的时间值。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# 业务意图：判断供应商是否具备推理能力并支持请求协议。
def _provider_supports(provider: Provider, protocol: str) -> bool:
    """
    判断供应商是否具备推理能力并支持请求协议。

    Args:
        provider: 供应商模型行。
        protocol: 客户端协议类型。

    Returns:
        供应商是否可以承接该协议的推理请求。
    """
    # 调用 descriptor_for_provider 获取 descriptor，供后续业务分支继续处理。
    descriptor = descriptor_for_provider(provider)
    # 已注册 descriptor 时，以声明式能力和协议集合为准，避免回退配置绕过能力边界。
    if descriptor is not None:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return descriptor.supports(ProviderCapability.INFERENCE) and protocol in descriptor.protocols
    # JSON 普通字典只读借用；其他输入保留原复制转换及其异常，不缓存配置内容。
    raw_config = provider.adapter_config
    # 保存 config 的阶段状态，供 _provider_supports 后续判断与输出复用
    config = raw_config if type(raw_config) is dict else dict(raw_config or {})
    # 调用 get 获取 configured，供后续业务分支继续处理。
    configured = config.get("supported_protocols")
    # 自定义供应商显式提供协议列表时只接受列表中的协议，不再叠加默认协议。
    if isinstance(configured, list):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return protocol in configured
    # 未提供显式列表时交给协议注册表按供应商类型和适配器配置判断。
    return protocol in supported_client_protocols(provider.provider_type, config)


# 业务意图：路由解析结果：候选账户列表与只读快照，用于准入冻结。
@dataclass(frozen=True)
class RoutingResolution:
    """路由解析结果：候选账户列表与只读快照，用于准入冻结。"""

    # 准备 policy_id，作为当前流程的中间状态或输出数据。
    policy_id: int
    # 准备 policy_version，作为当前流程的中间状态或输出数据。
    policy_version: int
    # 准备 candidate_snapshot，作为当前流程的中间状态或输出数据。
    candidate_snapshot: dict[str, Any]


# 业务意图：基于 SQLAlchemy 的路由解析器：别名→规范模型→可用账户排序。
class SqlAlchemyRoutingResolver:
    """基于 SQLAlchemy 的路由解析器：别名→规范模型→可用账户排序。"""

    # 业务意图：注入当前请求使用的异步数据库会话。
    def __init__(self, session: AsyncSession) -> None:
        """注入当前请求使用的异步数据库会话。"""
        # 准备 self._session，作为当前流程的中间状态或输出数据。
        self._session = session

    # 业务意图：解析请求可用的供应账户候选。
    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("routing")
    async def resolve(
        self,
        *,
        enterprise_id: int,
        access_key_id: int,
        source_collection_id: int,
        requested_model: str,
        protocol: str,
        at: datetime,
        entropy_key: str = "",
    ) -> RoutingResolution:
        """
        解析请求可用的供应账户候选。

        结合模型别名、企业范围、供应商能力与账户健康度生成有序候选，
        并输出可冻结的 routing snapshot。

        Args:
            enterprise_id: 当前企业 ID。
            access_key_id: 当前访问密钥 ID。
            source_collection_id: 已解析的规范模型 ID。
            requested_model: 客户端请求的原始模型名。
            protocol: 客户端协议类型。
            at: 本次请求采用的时间点。

        Returns:
            包含策略版本和可调度账户快照的路由结果。

        Raises:
            GatewayError: 没有可用策略、账户池、模型或可调度账户时抛出。
        """
        # Collection routes are explicit enterprise configuration. Alias edits never retarget them.
        rows = (
            (
                await self._session.execute(
                    select(RoutingPolicy).where(
                        RoutingPolicy.enterprise_id == enterprise_id,
                        RoutingPolicy.scope_key == f"enterprise:{enterprise_id}",
                        RoutingPolicy.collection_id == source_collection_id,
                        RoutingPolicy.status == "active",
                        RoutingPolicy.enabled.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        # 经 evaluate_policies 取得 decision，供 resolve 后续步骤使用
        decision = evaluate_policies(
            cast(Iterable[RoutingPolicyLike], rows),
            model=requested_model,
            access_key_id=access_key_id,
            entropy_key=str(access_key_id),
        )
        # 经 next 取得 policy，供 resolve 后续步骤使用
        policy = next((row for row in rows if decision.matched and row.id == decision.matched.id), None)
        # No implicit platform/default-pool fallback is permitted.
        if policy is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError("routing_policy_unavailable", status_code=503)

        # Retain this identity across candidate resolution to avoid a second collection read.
        from app.domains.accounting.rate_models import ModelCollection

        # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
        from app.domains.supply.collection_candidates import resolve_collection_candidates

        # 异步调用完成后保留 collection_row，供 resolve 后续步骤使用
        collection_row = await self._session.get(ModelCollection, source_collection_id)
        # 用 collection_row、collection_row.enterprise_id、enterprise_id、collec… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if collection_row is None or collection_row.enterprise_id != enterprise_id or collection_row.status != "active":
            # 终止 resolve 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayError("collection_unavailable", status_code=503)

        # 异步调用完成后保留 resolved，供 resolve 后续步骤使用
        resolved = await resolve_collection_candidates(
            self._session,
            enterprise_id=enterprise_id,
            collection_id=source_collection_id,
            policy=policy,
            protocol=protocol,
            entropy_key=entropy_key,
        )
        # 按此处筛选与映射规则准备 candidates，限定后续处理的数据范围
        candidates = [{**item, "collection_version": int(collection_row.version)} for item in resolved]
        # 用 candidates 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not candidates:
            # 终止 resolve 此条失败路径，将异常交给调用方决定后续处理
            raise GatewayError("no_schedulable_account", status_code=503)
        # 对候选内容做稳定摘要，供后续 request/attempt 校验路由快照是否被篡改。
        candidate_checksum = hashlib.sha256(
            json.dumps(candidates, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return RoutingResolution(
            policy_id=int(policy.id),
            policy_version=int(policy.revision),
            candidate_snapshot={
                "policy_code": policy.code,
                "enterprise_id": enterprise_id,
                "collection_id": source_collection_id,
                "policy_id": int(policy.id),
                "policy_revision": int(policy.revision),
                "requested_collection_id": source_collection_id,
                "candidate_checksum": candidate_checksum,
                "candidates": candidates,
            },
        )


# 业务意图：准入结果：预留额度、估算估值、冻结的费率与路由快照。
@dataclass(frozen=True)
class GatewayAdmissionResult:
    """准入结果：预留额度、估算估值、冻结的费率与路由快照。"""

    # 准备 command，作为当前流程的中间状态或输出数据。
    command: AdmissionCommand | None
    # 准备 outbound_body，作为当前流程的中间状态或输出数据。
    outbound_body: dict[str, Any]
    # 准备 authenticated，作为当前流程的中间状态或输出数据。
    authenticated: AuthenticatedAccessKey
    # 准备 user_limit_lease，作为当前流程的中间状态或输出数据。
    user_limit_lease: Any
    # 准备 replay_request，作为当前流程的中间状态或输出数据。
    replay_request: GatewayRequestState | None = None


# 业务意图：Authenticate, secure, value, and route before durable admission.
class ProductionGatewayAdmission:
    """
    Authenticate, secure, value, and route before durable admission.

    生产环境网关准入服务：额度预冻结与路由/费率快照冻结。
    """

    # 业务意图：装配模型身份、路由与权限依赖；价格在 attempt 路由后解析。
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        common: dict[str, Any],
    ) -> None:
        """装配模型身份、路由与权限依赖；价格在 attempt 路由后解析。"""
        # 准备 self._session_factory，作为当前流程的中间状态或输出数据。
        self._session_factory = session_factory
        # 准备 self._common，作为当前流程的中间状态或输出数据。
        self._common = common

    # 业务意图：执行生产准入：鉴权、内容校验、限流和路由候选准备。
    # Time the existing boundary without changing its transaction or exception semantics.
    @performance.timed("admission")
    async def __call__(
        self,
        *,
        raw_key: str,
        body: dict[str, Any],
        protocol: str,
        idempotency_key: str | None,
        client_ip: str | None,
        stream: bool,
    ) -> GatewayAdmissionResult:
        """
        执行生产准入：鉴权、内容校验、限流和路由候选准备。

        主链路步骤：解析模型别名与估算数量 → 冻结候选路由 → 返回 Admission。
        供应商、账号和实际模型由 attempt 选定后才允许解析价格和预留。

        Args:
            raw_key: 客户端提交的访问密钥。
            body: 客户端原始请求体。
            protocol: 客户端协议类型。
            idempotency_key: 可选的客户端幂等键。
            client_ip: 客户端来源 IP。
            stream: 是否为流式请求。

        Returns:
            新建请求的准入命令，或幂等命中时的可重放请求状态。

        Raises:
            GatewayError: 鉴权、权限、内容、限流、模型、路由或额度账户校验失败时抛出。
        """
        # 入口只接受网关支持的协议，其他值不会进入鉴权或数据库流程。
        if protocol not in _PROTOCOLS:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError("client_protocol_unsupported", status_code=400)
        # IP 白名单检查需要明确的来源地址；缺失时按权限错误拒绝。
        if client_ip is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise GatewayError("client_ip_required", status_code=403)
        # 准备 lease，作为当前流程的中间状态或输出数据。
        lease = None
        # 会话上下文覆盖全部准入查询；异常路径会释放已经取得的用户限流租约。
        async with self._session_factory() as session:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 先鉴权取得企业、用户和访问密钥身份，后续所有查询都以该身份限定范围。
                authenticated = await self._common["access_keys"].authenticate(session, raw_key)
                # 调用 int 获取 enterprise_id，供后续业务分支继续处理。
                enterprise_id = int(authenticated.key.enterprise_id)
                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(
                    stage="ip_policy",
                    enterprise_id=enterprise_id,
                    user_id=int(authenticated.user.id),
                    access_key_id=int(authenticated.key.id),
                )
                # 调用 check_ip_whitelist 获取 whitelist，供后续业务分支继续处理。
                whitelist = await SecurityService.check_ip_whitelist(
                    session,
                    "proxy_api",
                    client_ip,
                    enterprise_id=enterprise_id,
                )
                # 未通过网关 IP 白名单时不继续解析 scope、内容或路由。
                if not whitelist.get("passed"):
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError("ip_not_allowed", status_code=403)
                # 优先使用数据库 UTC 时间作为准入时间，数据库不可用时才回退到进程 UTC 时钟。
                now_value = await session.scalar(select(func.utc_timestamp(6)))
                # 调用 _utc 获取 at，供后续业务分支继续处理。
                at = _utc(now_value or datetime.now(UTC))
                # 根据认证身份解析计费 scope，后续 admission context 会冻结该结果。
                await request_audit.emit(stage="scope")
                # 调用 resolve 获取 scope，供后续业务分支继续处理。
                scope = await self._common["scope_resolver"].resolve(
                    session,
                    authenticated,
                    client_type=protocol,
                    now=at,
                )

                # 调用 request_payload_hash 获取 payload_digest，供后续业务分支继续处理。
                from app.domains.accounting.client_context import client_capability_headers

                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 经 client_capability_headers 取得 capability_headers，供 __call__ 后续步骤使用
                    capability_headers = client_capability_headers()
                # 捕获此处列出的异常，按该分支的规则处理失败
                except ValueError:
                    # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                    raise GatewayError("invalid_protocol_header", status_code=400) from None
                # 经 request_payload_hash 取得 payload_digest，供 __call__ 后续步骤使用
                payload_digest = request_payload_hash(
                    {"body": body, "protocol_headers": capability_headers} if capability_headers else body
                )
                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(stage="idempotency")
                # 提供幂等键时先查找同一企业/密钥/协议下的已有请求。
                if idempotency_key:
                    # 调用 scalar_one_or_none 获取 existing，供后续业务分支继续处理。
                    existing = (
                        await session.execute(
                            select(GatewayRequest).where(
                                GatewayRequest.enterprise_id == enterprise_id,
                                GatewayRequest.access_key_id == authenticated.key.id,
                                GatewayRequest.client_type == protocol,
                                GatewayRequest.client_idempotency_key == idempotency_key,
                            )
                        )
                    ).scalar_one_or_none()
                    # 已有请求只允许 payload 完全一致；不一致表示幂等键被错误复用。
                    if existing is not None:
                        # 根据 existing.request_payload_hash != payload_digest 选择对应业务分支。
                        if existing.request_payload_hash != payload_digest:
                            # 显式终止当前流程并向上层传递可识别的错误。
                            raise GatewayError("idempotency_payload_conflict", status_code=409)
                        # 调用 emit 完成当前阶段的外部交互或状态处理。
                        # A released ticket is a new admission decision for the same request.
                        # Re-run content, scope, routing and tier checks before claiming it.
                        if existing.status != "waiting_quota_cycle":
                            await request_audit.emit(request_id=existing.request_id, replayed=True)

                            # 命中同一 payload 时返回原请求状态，不再次创建 request 或派发 attempt。
                            from app.domains.accounting.gateway_production import request_state_from_model

                            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                            return GatewayAdmissionResult(
                                None,
                                dict(body),
                                authenticated,
                                await acquire_user_limit(self._common["user_request_limiter"], authenticated),
                                request_state_from_model(existing, None),
                            )
                    # 准备 request_id，作为当前流程的中间状态或输出数据。
                request_id = (
                    (
                        "req-"
                        + hashlib.sha256(
                            f"{enterprise_id}:{authenticated.key.id}:{protocol}:{idempotency_key}".encode()
                        ).hexdigest()[:32]
                    )
                    if idempotency_key
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else f"req-{uuid4().hex}"
                )
                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(stage="content", validation_request_id=request_id)
                # 输入内容策略先记录/校验安全事件；被拒绝时提交事件后转换为网关错误。
                try:
                    # 调用 validate_content 获取 safe_body，供后续业务分支继续处理。
                    safe_body = await validate_content(
                        session,
                        enterprise_id=enterprise_id,
                        user_id=int(authenticated.user.id),
                        access_key_id=int(authenticated.key.id),
                        request_id=request_id,
                        protocol=protocol,
                        model=str(body.get("model") or ""),
                        stage="input",
                        value=dict(body),
                    )
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except ContentSafetyRejectedError as error:
                    # 拒绝事件已经由校验器写入当前会话，先提交再向客户端返回稳定错误码。
                    await session.commit()
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError(
                        error.reason_code,
                        status_code=error.status_code,
                        details=error.details,
                    ) from None
                # 通过校验也要提交可能产生的审计事件，再取得限流租约。
                await session.commit()
                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(stage="user_limits")
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                # 在幂等请求/预占/上游派发之前执行共享准入，依赖故障直接拒绝。
                lease = await acquire_user_limit(self._common["user_request_limiter"], authenticated)
                # 新模型请求受部署签名人数约束；已接受请求的幂等重放已在上方返回。
                try:
                    # 等待 require_model_inference 完成 __call__ 此阶段的边界操作
                    await require_model_inference(session)
                # 捕获此处列出的异常，按该分支的规则处理失败
                except LicensingError as error:
                    # 保留稳定授权原因和 HTTP 状态，客户端不得误把拒绝当成上游故障。
                    raise GatewayError(error.code, status_code=error.status_code) from None
                # 调用 get 获取 requested_model，供后续业务分支继续处理。
                requested_model = safe_body.get("model")
                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(stage="routing", request_id=request_id)
                # 内容策略可能返回非字符串或空模型；此时无法解析规范模型别名。
                if not isinstance(requested_model, str) or not requested_model:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError("model_required", status_code=400)
                # 调用 SqlAlchemyRateCatalogSource 获取 alias_source，供后续业务分支继续处理。
                alias_source = SqlAlchemyRateCatalogSource(session, enterprise_id)
                # 按规范化模型名、协议和准入时间读取当前有效别名。
                aliases = list(
                    await alias_source.find_aliases(
                        normalize_model_alias(requested_model),
                        protocol,
                        at,
                    )
                )
                # 准备 exact，作为当前流程的中间状态或输出数据。
                exact = [item for item in aliases if item.client_type == protocol]
                # 优先采用协议精确别名；没有精确别名时才允许通用别名。
                alias_candidates = exact or [item for item in aliases if item.client_type is None]
                # 必须得到唯一映射，否则无法冻结确定的计价模型。
                if len(alias_candidates) != 1:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError("collection_mapping_missing", status_code=503)
                # 准备 alias_row，作为当前流程的中间状态或输出数据。
                alias_row = alias_candidates[0]
                # 别名规范化版本必须与当前代码一致，避免不同算法生成不兼容的快照。
                if alias_row.normalization_version != ALIAS_NORMALIZATION_VERSION:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError("collection_alias_version_unsupported", status_code=503)
                # 调用 ModelCollectionIdentity 获取 collection，供后续业务分支继续处理。
                collection = ModelCollectionIdentity(
                    id=alias_row.collection_id,
                    code=alias_row.collection_code,
                    model_family=alias_row.model_family,
                )
                # 只冻结请求级模型、服务等级、估算数量和时间；供应商/账号在 attempt 阶段再确定。
                try:
                    # 保存 client_tier 的阶段状态，供 __call__ 后续判断与输出复用
                    client_tier = parse_client_tier(body) if protocol.startswith("openai_") else None
                # 捕获此处列出的异常，按该分支的规则处理失败
                except ValueError:
                    # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                    raise GatewayError("invalid_service_tier", status_code=400) from None
                # 依据 client_tier、protocol.startswith 区分处理路径，保证 __call__ 只执行适用分支
                if client_tier is None and not protocol.startswith("openai_"):
                    # 经 unicodedata.normalize(…).strip(…).casefold 取得 historical_tier，供 __call__ 后续步骤使用
                    historical_tier = (
                        unicodedata.normalize("NFKC", str(safe_body.get("service_tier") or "default"))
                        .strip()
                        .casefold()
                    )
                    # 用 historical_tier 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if historical_tier not in {"default", "standard", "priority", "batch"}:
                        # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                        raise GatewayError("quota_eq_service_tier_unsupported", status_code=400)
                # 经 GatewayAdmissionPricing 取得 pricing_input，供 __call__ 后续步骤使用
                pricing_input = GatewayAdmissionPricing(
                    requested_model_raw=requested_model,
                    collection_alias=CollectionAliasIdentity(
                        id=alias_row.id,
                        alias=alias_row.alias,
                        normalized_alias=alias_row.normalized_alias,
                        client_type=alias_row.client_type,
                        normalization_version=alias_row.normalization_version,
                        collection=collection,
                    ),
                    normalized_service_tier=normalize_service_tier(
                        client_tier.normalized
                        if client_tier is not None
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else (str(safe_body["service_tier"]) if safe_body.get("service_tier") else None)
                    ),
                    estimated_quantities=estimate_tokens(safe_body).normalized_quantities(),
                    admitted_at=at,
                )
                # 根据企业/系统策略解析候选账户，并把策略版本及候选摘要写入准入上下文。
                routing = await SqlAlchemyRoutingResolver(session).resolve(
                    enterprise_id=enterprise_id,
                    access_key_id=int(authenticated.key.id),
                    source_collection_id=pricing_input.collection_alias.collection.id,
                    entropy_key=request_id,
                    requested_model=pricing_input.requested_model_raw,
                    protocol=protocol,
                    at=at,
                )

                # 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
                from app.domains.governance.models import QuotaAccount

                # 调用 emit 完成当前阶段的外部交互或状态处理。
                await request_audit.emit(stage="quota_account")
                # 调用 scalar_one_or_none 获取 quota_account，供后续业务分支继续处理。
                quota_account = (
                    await session.execute(
                        select(QuotaAccount).where(
                            QuotaAccount.enterprise_id == enterprise_id,
                            QuotaAccount.scope_type == "access_key",
                            QuotaAccount.access_key_id == authenticated.key.id,
                            QuotaAccount.status == "active",
                        )
                    )
                ).scalar_one_or_none()
                # 没有 active 的访问密钥额度账户时不能安全预冻结或结算请求。
                if quota_account is None:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise GatewayError("quota_account_unavailable", status_code=503)

                # Derive affinity after authentication and model resolution; keep plaintext out of storage.
                from app.domains.accounting.client_context import conversation_key_hash

                # 经 conversation_key_hash 取得 sticky_key，供 __call__ 后续步骤使用
                sticky_key = conversation_key_hash(
                    body,
                    enterprise_id=enterprise_id,
                    access_key_id=int(authenticated.key.id),
                    protocol=protocol,
                    model_id=pricing_input.collection_alias.collection.id,
                )
                # 经 dict 取得 routing_snapshot，供 __call__ 后续步骤使用
                routing_snapshot = dict(routing.candidate_snapshot)
                # 依据 sticky_key 区分处理路径，保证 __call__ 只执行适用分支
                if sticky_key is not None:
                    # 经 sticky_key.hex 取得 routing_snapshot['sticky_key_hash']，供 __call__ 后续步骤使用
                    routing_snapshot["sticky_key_hash"] = sticky_key.hex()
                # 保存 routing_snapshot['client_protocol_headers'] 的阶段状态，供 __call__ 后续判断与输出复用
                routing_snapshot["client_protocol_headers"] = capability_headers
                # Continuation IDs are scoped to the authenticated key, never treated as generic affinity.
                if protocol == "openai_responses" and safe_body.get("previous_response_id") is not None:
                    # 复用共享边界 app.domains.accounting.response_affinity，避免在本模块复制其规则
                    from app.domains.accounting.response_affinity import continuation_route, response_id

                    # 经 response_id 取得 previous，供 __call__ 后续步骤使用
                    previous = response_id(safe_body["previous_response_id"])
                    # 用 previous 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if previous is None:
                        # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                        raise GatewayError("invalid_previous_response_id", status_code=400)
                    # 异步调用完成后保留 continuation，供 __call__ 后续步骤使用
                    continuation = await continuation_route(
                        session,
                        enterprise_id=enterprise_id,
                        access_key_id=int(authenticated.key.id),
                        previous_response_id=previous,
                    )
                    # 用 continuation、pricing_input.collection_alias.collection.id、contin… 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if (
                        continuation is None
                        or continuation.get("served_collection_id") != pricing_input.collection_alias.collection.id
                    ):
                        # 终止 __call__ 此条失败路径，将异常交给调用方决定后续处理
                        raise GatewayError("response_continuation_unavailable", status_code=409)
                    # 保存 routing_snapshot['response_continuation'] 的阶段状态，供 __call__ 后续判断与输出复用
                    routing_snapshot["response_continuation"] = continuation

                # HMAC only: fixed instructions/system/tools, not plaintext or the changing conversation tail.
                from app.domains.accounting.cache_observation import prefix_fingerprint

                # 经 prefix_fingerprint 取得 routing_snapshot['prefix_hmac']，供 __call__ 后续步骤使用
                routing_snapshot["prefix_hmac"] = prefix_fingerprint(
                    safe_body,
                    enterprise_id=enterprise_id,
                    access_key_id=int(authenticated.key.id),
                    protocol=protocol,
                )
                # 将身份、计费 scope、额度账户和路由快照组装成后续状态机共享的上下文。
                # 同一次准入只读取一次配置，并同时冻结到上下文和可持久化的快照中。
                max_attempts = settings.GATEWAY_MAX_BILLABLE_ATTEMPTS
                # 经 AdmissionContext 取得 context，供 __call__ 后续步骤使用
                context = AdmissionContext(
                    user_id=int(scope.user_id),
                    user_primary_department_id=int(scope.user_primary_department_id),
                    accounting_scope=AccountingScope(scope.accounting_scope),
                    department_id=scope.department_id,
                    project_id=scope.project_id,
                    project_department_allocation_id=scope.project_department_allocation_id,
                    scope_snapshot=scope,
                    quota_account_id=int(quota_account.id),
                    routing_policy_id=routing.policy_id,
                    routing_policy_version=routing.policy_version,
                    routing_candidate_snapshot=routing_snapshot,
                    max_billable_attempts=max_attempts,
                )
                # AdmissionCommand 是状态机创建 durable request 所需的完整冻结输入。
                command = AdmissionCommand(
                    identity=RequestIdentity(
                        enterprise_id=enterprise_id,
                        access_key_id=int(authenticated.key.id),
                        client_type=protocol,
                        client_idempotency_key=idempotency_key,
                        payload_hash=payload_digest,
                    ),
                    requested_model_raw=pricing_input.requested_model_raw,
                    protocol=protocol,
                    stream=stream,
                    pricing_input=pricing_input,
                    received_at=at,
                    request_snapshot={
                        "client_service_tier": {
                            "present": client_tier.present,
                            "raw": client_tier.raw,
                            "normalized": client_tier.normalized,
                        }
                        if client_tier is not None
                        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                        else None,
                        "request_id": request_id,
                        "retry_policy": {
                            "version": "server-retry-v1",
                            "max_billable_attempts": max_attempts,
                        },
                        "reservation_expires_at": (
                            at + timedelta(seconds=settings.GATEWAY_QUOTA_RESERVATION_SECONDS)
                        ).isoformat(),
                    },
                    context=context,
                )
                # 返回准入命令；用户限流租约的释放责任随结果交给后续请求生命周期。
                return GatewayAdmissionResult(
                    command,
                    dict(safe_body),
                    authenticated,
                    lease,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except DomainRuntimeError as error:
                # 领域异常不会继续占用准入阶段租约，转换后只向 API 暴露稳定 code/status。
                if lease is not None:
                    # 调用 release 完成当前阶段的外部交互或状态处理。
                    await self._common["user_request_limiter"].release(lease)
                # 显式终止当前流程并向上层传递可识别的错误。
                raise GatewayError(error.code, status_code=error.status_code) from None
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException:
                # 取消或未预期异常也尝试释放租约，然后保留原异常传播给上层。
                if lease is not None:
                    # 调用 release 完成当前阶段的外部交互或状态处理。
                    await self._common["user_request_limiter"].release(lease)
                # 显式终止当前流程并向上层传递可识别的错误。
                raise


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = [
    "GatewayAdmissionResult",
    "ProductionGatewayAdmission",
    "RoutingResolution",
    "SqlAlchemyRoutingResolver",
]
