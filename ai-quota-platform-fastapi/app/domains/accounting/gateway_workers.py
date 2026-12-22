"""
Single-owner production passes for gateway recovery and unknown liability.

网关后台巡检任务：unknown 负债估算结算与卡死请求恢复。

由定时任务单写方调用，避免多 worker 并发重复结算同一负债。
"""

# 模块说明：实现 gateway_workers 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 gateway_workers 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 gateway_workers 使用标准接口完成其职责
from decimal import Decimal

# 装配 logging 依赖，使 gateway_workers 使用标准接口完成其职责
import logging

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 网关各入口共享部署配置；不改变已持久化的请求或租约事实。
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.accounting.application，避免在本模块复制其规则
from app.domains.accounting.application import (
    RecordGovernanceUsageCommand,
    build_governance_usage_fact,
    ensure_usage_outbox,
)

# 复用共享边界 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    USAGE_NORMALIZATION_VERSION,
    EvidenceMode,
    ModelCollectionIdentity,
    ModelIdentitySnapshot,
    NormalizedQuantitySnapshot,
    RawUsageSnapshot,
    UsageFactContext,
    UsageNormalizationResult,
    UsageQuality,
)

# 复用共享边界 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import FrozenAttemptPricing

# 复用共享边界 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import (
    SqlAlchemyGatewayLifecycle,
    _alias_from_json,
    _scope_from_json,
)

# 复用共享边界 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayRecoveryWorker

# 复用共享边界 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用共享边界 app.domains.accounting.repository，避免在本模块复制其规则
from app.domains.accounting.repository import SqlAlchemyAccountingRepository

# 复用共享边界 app.domains.accounting.upstream_http，避免在本模块复制其规则
from app.domains.accounting.upstream_http import ProductionHttpUpstream

# 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用共享边界 app.domains.governance.reset_runtime，避免在本模块复制其规则
from app.domains.governance.reset_runtime import process_unknown_usage_deadlines

# 复用共享边界 app.domains.runtime，避免在本模块复制其规则
from app.domains.runtime import CredentialResolver, _credential_key_provider, _fingerprint_keyring

# 复用共享边界 app.utils.redis_client，避免在本模块复制其规则
from app.utils.redis_client import get_redis


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.scheduled_tasks.gateway_workers")


# 业务意图：基于准入时冻结的估算用量，为超期 unknown 负债生成 ESTIMATED 用量事实.
async def _estimated_fact(
    session: AsyncSession,
    attempt: ProviderAttempt,
    request: GatewayRequest,
    reservation: QuotaReservation,
) -> tuple[int, Decimal]:
    """
    基于准入时冻结的估算用量，为超期 unknown 负债生成 ESTIMATED 用量事实.

    在 unknown_usage_deadline 到期后调用：用量取自 request.estimate_snapshot，
    而非上游真实 usage，语义标记 reconciliation_required，便于后续对账修正。

    Args:
        session: 当前异步数据库会话。
        attempt: 超期的 ProviderAttempt。
        request: 对应 GatewayRequest。
        reservation: 关联的额度预留。

    Returns:
        (fact_id, quota_eq_amount) 元组。

    Raises:
        RuntimeError: 服务模型缺失或与已有 fact 载荷冲突。
    """
    # 使用 route-specific attempt 冻结的估算快照，而非上游实测 usage。
    snapshot = dict(request.estimate_snapshot or {})
    # 调用 from_json 获取 pricing，供后续业务分支继续处理。
    if attempt.pricing_snapshot is None:
        # 终止 _estimated_fact 此条失败路径，将异常交给调用方决定后续处理
        raise TypeError("frozen_pricing_snapshot_invalid")
    # 经 FrozenAttemptPricing.from_snapshot 取得 pricing，供 _estimated_fact 后续步骤使用
    pricing = FrozenAttemptPricing.from_snapshot(dict(attempt.pricing_snapshot))
    # 调用 _alias_from_json 获取 alias，供后续业务分支继续处理。
    alias = _alias_from_json(dict(snapshot["collection_alias"]))
    # 调用 from_json 获取 quantities，供后续业务分支继续处理。
    quantities = NormalizedQuantitySnapshot.from_json(dict(snapshot["estimated_quantities"]))
    # 调用 RawUsageSnapshot 获取 raw，供后续业务分支继续处理。
    raw = RawUsageSnapshot(
        protocol=request.client_type,
        raw_input_tokens=quantities.input_tokens,
        raw_output_tokens=quantities.output_tokens,
        raw_cache_read_tokens=quantities.cache_read_tokens,
        raw_cache_creation_tokens=quantities.cache_creation_tokens,
        raw_reasoning_tokens=quantities.reasoning_tokens,
        raw_total_tokens=quantities.total_tokens,
        parse_version="estimated-deadline-v1",
        evidence_version=f"estimated-{attempt.id}",
        upstream_request_id=attempt.upstream_request_id,
        upstream_reported_model=attempt.upstream_reported_model,
        response_status=attempt.status_code,
        provider_usage={"source": "frozen_admission_estimate"},
        semantics={"reconciliation_required": True},
    )
    # 调用 UsageNormalizationResult 获取 normalization，供后续业务分支继续处理。
    normalization = UsageNormalizationResult(
        raw_usage=raw,
        normalized_quantities=quantities,
        usage_normalization_version=USAGE_NORMALIZATION_VERSION,
    )
    # 保存 served 的阶段状态，供 _estimated_fact 后续判断与输出复用
    served = alias.collection
    # 调用 UsageFactContext 获取 context，供后续业务分支继续处理。
    context = UsageFactContext(
        enterprise_id=request.enterprise_id,
        request_id=request.request_id,
        provider_attempt_id=attempt.id,
        quota_reservation_id=reservation.id,
        scope=_scope_from_json(request.scope_snapshot),
        provider_id=attempt.provider_id,
        provider_scope_key=attempt.provider_scope_key,
        provider_account_id=attempt.account_id,
        account_scope_key=attempt.account_scope_key,
        client_type=request.client_type,
        routing_snapshot={
            **dict(request.routing_candidate_snapshot or {}),
            **(
                {"trace_id": snapshot["trace_id"]}
                if isinstance(snapshot.get("trace_id"), str) and snapshot["trace_id"]
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else {}
            ),
            "actual_target_id": attempt.route_target_id,
            "actual_pool_id": attempt.target_pool_id,
            "collection_version": attempt.collection_version,
            "account_model_binding_id": attempt.account_model_binding_id,
            "remote_model_id": attempt.remote_model_id,
        },
        model_identity=ModelIdentitySnapshot(
            requested_model_raw=request.requested_model_raw,
            collection_alias=alias,
            served_collection=ModelCollectionIdentity(
                id=int(served.id),
                code=served.code,
                model_family=served.model_family,
            ),
            valuation_model=ModelCollectionIdentity(
                id=int(served.id),
                code=served.code,
                model_family=served.model_family,
            ),
        ),
        normalized_service_tier=str(request.normalized_service_tier),
        # 恢复结算只记录准入目录的审计身份，实际价格从尝试冻结契约读取。
        quota_eq_rate_catalog_id=pricing.rule.catalog_snapshot.get("id"),
        stream=bool(request.stream),
        cost_version_id_at_dispatch=attempt.cost_version_id_at_dispatch,
    )
    # 准备 accounted_at，作为当前流程的中间状态或输出数据。
    accounted_at = attempt.unknown_usage_deadline_at or attempt.terminal_at or datetime.now(UTC).replace(tzinfo=None)
    # 数据库时间可能是 naive UTC；统一补齐时区后再交给事实构造器。
    if accounted_at.tzinfo is None:
        # 调用 replace 获取 accounted_at，供后续业务分支继续处理。
        accounted_at = accounted_at.replace(tzinfo=UTC)
    # 质量标记 ESTIMATED + HYBRID，后续可用真实用量替换/冲正。
    fact = build_governance_usage_fact(
        RecordGovernanceUsageCommand(
            context=context,
            normalization=normalization,
            pricing=pricing,
            usage_quality=UsageQuality.ESTIMATED,
            evidence_mode=EvidenceMode.HYBRID,
            evidence_snapshot={
                "source": "unknown_usage_deadline",
                "attempt_id": int(attempt.id),
            },
            accounted_at=accounted_at,
        )
    )
    # 调用 SqlAlchemyAccountingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyAccountingRepository(session)
    # 按 fact_key 幂等：已存在则校验哈希一致后复用。
    existing = await repository.get_fact_by_key(request.enterprise_id, fact.fact_key)
    # 同一 fact_key 只能对应同一 payload；哈希冲突必须阻止错误覆盖。
    if existing is not None:
        # 根据 existing.fact_payload_hash != fact.fact_payload_hash 选择对应业务分支。
        if existing.fact_payload_hash != fact.fact_payload_hash:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise RuntimeError("estimated_usage_fact_conflict")
        # 准备 fact，作为当前流程的中间状态或输出数据。
        fact = existing
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 首次处理才追加事实，重复扫描复用已有事实对象。
        fact = await repository.append_fact(fact)
    # outbox 追加由 repository 保证幂等，供后续后台消费者处理估算事实。
    await ensure_usage_outbox(repository, fact, replayed=existing is not None)
    # 准备 fact_id，作为当前流程的中间状态或输出数据。
    fact_id = fact.id
    # append/复用后必须拿到数据库事实 ID，才能向调用方返回稳定结果。
    if fact_id is None:
        # 显式终止当前流程并向上层传递可识别的错误。
        raise RuntimeError("estimated_usage_fact_id_missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return int(fact_id), fact.quota_eq_amount


# 业务意图：扫描并结算已到期的 unknown 用量负债.
async def run_unknown_usage_deadline_pass(*, limit: int = 100) -> int:
    """
    扫描并结算已到期的 unknown 用量负债.

    委托 governance.reset_runtime.process_unknown_usage_deadlines，
    以 _estimated_fact 作为估算事实工厂，按 limit 批处理。

    Args:
        limit: 单次最多处理条数，默认 100。

    Returns:
        本轮估算结算的条数。
    """
    # 调用 now 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC)
    # The runtime owns one transaction per request and passes that same session into fact/outbox persistence.
    count = await process_unknown_usage_deadlines(
        async_session,
        estimated_fact_factory=_estimated_fact,
        now=now,
        limit=limit,
    )
    # 有估算结算时记录 warning，便于运营发现 unknown 负债已越过 SLA。
    if count:
        # 调用 warning 完成当前阶段的外部交互或状态处理。
        logger.warning("estimated %s expired unknown gateway liabilities", count)

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(succeeded=count)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return count


# 业务意图：执行网关恢复巡检：处理卡在 dispatching/unknown 的请求.
async def run_gateway_recovery_pass(*, limit: int = 100) -> dict[str, int]:
    """
    执行网关恢复巡检：处理卡在 dispatching/unknown 的请求.

    装配生产生命周期、HTTP 上游与凭据解析，调用 GatewayRecoveryWorker.run_once，
    按配置的资源租约时长识别未继续心跳的 stale 尝试。

    Args:
        limit: 单次恢复候选上限。

    Returns:
        恢复动作计数字典（由 GatewayRecoveryWorker 定义）。
    """
    # 恢复 worker 使用共享 Redis 客户端建立生命周期端口和租约边界。
    redis = await get_redis()
    # 调用 SqlAlchemyGatewayLifecycle 获取 lifecycle，供后续业务分支继续处理。
    lifecycle = SqlAlchemyGatewayLifecycle(async_session, redis=redis)
    # 上游适配器通过密钥解析器取得凭据，不在 worker 中读取或缓存明文凭据。
    upstream = ProductionHttpUpstream(
        async_session,
        CredentialResolver(
            key_provider=_credential_key_provider(),
            fingerprinter=_fingerprint_keyring(),
        ),
    )
    # 以配置的资源租约期限为 stale 边界，和在线续租使用同一时间尺度。
    result = await GatewayRecoveryWorker(lifecycle, upstream).run_once(
        stale_before=datetime.now(UTC) - timedelta(seconds=settings.GATEWAY_RESOURCE_LEASE_SECONDS),
        limit=limit,
    )
    # 只有实际发生动作时才写 info，避免空轮询制造噪声。
    if any(result.values()):
        # 调用 info 完成当前阶段的外部交互或状态处理。
        logger.info("gateway recovery pass: %s", result)

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 将 unknown 计为 pending，其余结果作为本轮成功处理数上报。
    record_pass_counts(
        claimed=sum(result.values()),
        succeeded=sum(result.values()) - result["unknown"],
        pending=result["unknown"],
        details=result,
    )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


async def run_gateway_settlement_pass(*, limit: int = 100) -> dict[str, int]:
    """Consume durable terminal work even after new async production has been disabled."""

    # 复用共享边界 app.background.results，避免在本模块复制其规则
    from app.background.results import record_pass_counts

    # 复用共享边界 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
    from app.domains.accounting.gateway_settlement import GatewaySettlementWorker

    # 经 SqlAlchemyGatewayLifecycle 取得 lifecycle，供 run_gateway_settlement_pass 后续步骤使用
    lifecycle = SqlAlchemyGatewayLifecycle(async_session, redis=await get_redis())
    # 经 GatewaySettlementWorker 取得 worker，供 run_gateway_settlement_pass 后续步骤使用
    worker = GatewaySettlementWorker(lifecycle)
    # 异步调用完成后保留 result，供 run_gateway_settlement_pass 后续步骤使用
    result = await worker.run_once(limit=limit)
    # 异步调用完成后保留 backlog，供 run_gateway_settlement_pass 后续步骤使用
    backlog = await worker.backlog()
    # 调用 record_pass_counts 完成 run_gateway_settlement_pass 此阶段的边界操作
    record_pass_counts(
        claimed=result["claimed"],
        succeeded=result["succeeded"],
        failed=result["retry"] + result["permanent"],
        pending=backlog["pending_tasks"],
        details={**result, **{key: value for key, value in backlog.items() if type(value) is int}},
    )
    # 依据 backlog 区分处理路径，保证 run_gateway_settlement_pass 只执行适用分支
    if backlog["pending_tasks"]:
        # 记录 run_gateway_settlement_pass 此路径的可观察结果，供问题定位与运行追踪使用
        logger.info(
            "gateway_settlement_backlog pending_tasks=%s permanent_tasks=%s oldest_pending_seconds=%s pending_quota_eq=%s",
            backlog["pending_tasks"],
            backlog["permanent_tasks"],
            backlog["oldest_pending_seconds"],
            backlog["pending_quota_eq"],
        )
    # 将 result 交还调用方，作为 run_gateway_settlement_pass 的处理结果
    return result


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["run_gateway_recovery_pass", "run_gateway_settlement_pass", "run_unknown_usage_deadline_pass"]
