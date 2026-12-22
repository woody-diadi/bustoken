"""CR-10/11 real MySQL accounting, supply rollback and recovery ownership."""

# All mutations use an independently owned acceptance schema and real SQL repositories.
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_gateway_recovery_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_gateway_recovery_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_gateway_recovery_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_recovery_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid 依赖，使 test_gateway_recovery_mysql 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_gateway_recovery_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import (
    AccountingScope,
    CollectionAliasIdentity,
    NormalizedQuantitySnapshot,
    ScopeSnapshot,
)

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import GatewayAttemptPricingService

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import (
    SqlAlchemyGatewayLifecycle,
    attempt_state_from_model,
    request_state_from_model,
)

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import (
    DispatchEvidence,
    GatewayRecoveryWorker,
    GatewayStateError,
    RecoveryDisposition,
    RecoveryEvidence,
)

# 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
from app.domains.accounting.gateway_settlement import GatewaySettlementWorker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, OutboxEvent, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 发布计费档案后才能发布供应原生价格，沿用真实发布校验。
from app.domains.governance.contracts import ReservationAuthorization

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaTransaction

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapProjection, ProviderUsageCapReservation

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema

# 恢复测试复用已发布原价夹具，避免沿用旧计费表造出的无效请求。
from test.support.payg import publish_fixture_payg


# Test timestamps align with the active quota window and inert acceptance prices.
pytestmark = pytest.mark.integration
# 为 gateway_recovery_mysql 准备 NOW 场景数据
NOW = datetime(2026, 8, 6, 2, tzinfo=UTC)


async def gateway_case(sessions: Any) -> Any:
    """Publish the fixture rule, reserve real quota and freeze a newly dispatched attempt."""
    # 为 gateway_case 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
    # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
    async with sessions() as db, db.begin():
        # 按固定恢复时钟准备准入价格，保证测试结果不依赖运行日期。
        await publish_fixture_payg(db, at=NOW)
        # 为 gateway_case 准备 quantities 场景数据
        quantities = NormalizedQuantitySnapshot(input_tokens=100, output_tokens=100)
        # 为 gateway_case 准备 pricing 场景数据
        pricing = await GatewayAttemptPricingService(db).prepare(
            enterprise_id=1,
            provider_id=1001,
            provider_account_id=3101,
            provider_model_id=11001,
            collection_id=10001,
            service_tier="default",
            estimated_quantities=quantities,
            governance_mode="payg",
            governance_exemption_reason=None,
            governance_exemption_approved_by_user_id=None,
            governance_exemption_approved_at=None,
            at=NOW,
        )
        # Preserve legal identities while replacing the legacy fixture's incomplete admission snapshot.
        identity = f"recovery-{uuid.uuid4().hex}"
        # 为 gateway_case 准备 canonical 场景数据
        canonical = await lifecycle._collection_identity(db, 10001)
        # 为 gateway_case 准备 alias 场景数据
        alias = CollectionAliasIdentity(10301, "deepseek-chat", "deepseek-chat", None, "alias-v1", canonical)
        # 为 gateway_case 准备 scope 场景数据
        scope = ScopeSnapshot(AccountingScope.PROJECT, 100, 10, 40, project_id=20, project_department_allocation_id=30)
        # 为 gateway_case 准备 request 场景数据
        request = clone(
            await db.get(GatewayRequest, 7001),
            request_id=identity,
            client_idempotency_key=identity,
            client_type="openai_chat",
            status="upstream_running",
            accumulated_quota_eq=Decimal(0),
            completed_at=None,
            accounted_at=None,
            estimate_snapshot={"collection_alias": alias.to_json(), "estimated_quantities": quantities.to_json()},
            scope_snapshot=scope.to_json(),
            routing_candidate_snapshot={},
        )
        # 通过 db.add 维护 gateway_case 的阶段集合，使后续成员处理基于最新状态
        db.add(request)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 gateway_case 准备 reservation 场景数据
        reservation = await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).create_reservation(
            ReservationAuthorization(
                enterprise_id=1,
                request_id=identity,
                attempt_no=1,
                quota_account_id=4005,
                access_key_id=40,
                estimated_quota_eq=pricing.quota_eq_amount,
                pricing_rule_id=pricing.rule.id,
                pricing_rule_checksum=pricing.rule.checksum,
                provider_id=1001,
                provider_account_id=3101,
                provider_model_id=11001,
                requested_collection_id=10001,
                service_tier="default",
                estimate_snapshot={"attempt_pricing": pricing.to_snapshot()},
                max_billable_attempts=1,
                expires_at=NOW + timedelta(minutes=10),
                quota_cycle_id=4201,
            )
        )
        # 为 gateway_case 准备 attempt 场景数据
        attempt = clone(
            await db.get(ProviderAttempt, 7002),
            request_id=identity,
            status="dispatching",
            quota_reservation_id=reservation.id,
            pricing_snapshot=pricing.to_snapshot(),
            quota_eq_pricing_rule_id=pricing.rule.id,
            pricing_rule_checksum=pricing.rule.checksum,
            estimated_quota_eq=pricing.quota_eq_amount,
            prepared_at=NOW,
            dispatch_started_at=NOW,
            heartbeat_at=NOW,
            terminal_at=None,
            raw_usage_snapshot=None,
            raw_usage_hash=None,
            upstream_idempotency_key=identity,
            status_code=None,
        )
        # 通过 db.add 维护 gateway_case 的阶段集合，使后续成员处理基于最新状态
        db.add(attempt)
        # Model actual outstanding supply ownership, retaining the fixture's legal policy/window bindings.
        cap = clone(
            await db.get(ProviderUsageCapReservation, 7301),
            request_id=identity,
            status="reserved",
            authorized_quota_eq=pricing.quota_eq_amount,
            settled_quota_eq=Decimal(0),
            released_quota_eq=Decimal(0),
            settled_at=None,
            released_at=None,
        )
        # 为 gateway_case 准备 window 场景数据
        window = clone(
            await db.get(AccountWindowReservation, 7201),
            request_id=identity,
            status="reserved",
            estimated_quota_eq=pricing.quota_eq_amount,
            confirmed_quota_eq=Decimal(0),
            settlement_quality=None,
            overrun_quota_eq=Decimal(0),
            settled_at=None,
            released_at=None,
        )
        # 调用 db.add_all 完成 gateway_case 此阶段的边界操作
        db.add_all([cap, window])
        # 为 gateway_case 准备 projection 场景数据
        projection = await db.scalar(
            select(ProviderUsageCapProjection)
            .where(
                ProviderUsageCapProjection.enterprise_id == 1,
                ProviderUsageCapProjection.access_key_id == 40,
                ProviderUsageCapProjection.quota_cycle_id == 4201,
                ProviderUsageCapProjection.provider_id == 1001,
            )
            .with_for_update()
        )
        # 推进 projection.inflight_quota_eq 的累计状态，让后续判定包含本轮处理结果
        projection.inflight_quota_eq += pricing.quota_eq_amount
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 将 lifecycle、request_state_from_model、request、reservatio… 交还调用方，作为 gateway_case 的处理结果
        return (
            lifecycle,
            request_state_from_model(request, reservation),
            attempt_state_from_model(attempt, protocol="openai_chat"),
        )


@pytest.mark.asyncio
async def test_financial_commit_supply_rollback_then_restart(
    settlement_schema: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inject failure after cap/window writes, then recover using a newly constructed lifecycle."""
    # 为 financial_commit_supply_rollback_then_restart 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 financial_commit_supply_rollback_then_restart 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 financial_commit_supply_rollback_then_restart 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 financial_commit_supply_rollback_then_restart 准备 evidence 场景数据
        evidence = DispatchEvidence(
            payload={},
            normalization=normalize_provider_usage(
                {"usage": {"prompt_tokens": 10, "completion_tokens": 5}},
                protocol="openai_chat",
            ),
            first_byte_received=True,
            status_code=200,
        )
        # 为 financial_commit_supply_rollback_then_restart 准备 (request, attempt) 场景数据
        request, attempt = await lifecycle.persist_attempt_evidence(
            request, attempt, evidence, at=NOW + timedelta(seconds=1)
        )
        # 为 financial_commit_supply_rollback_then_restart 准备 (request, attempt, amount) 场景数据
        request, attempt, amount = await lifecycle.account_usage(request, attempt, evidence, final_attempt=True, at=NOW)
        # 核对 request.status.value 满足 financial_commit_supply_rollback_then_restart 的预期契约
        assert request.status.value == "accounting_pending"
        # Failing lease cleanup happens after real cap and window SQL writes, so the supply transaction must roll back.
        monkeypatch.setattr(lifecycle, "_release_lease", AsyncMock(side_effect=RuntimeError("supply interrupted")))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 financial_commit_supply_rollback_then_restart 通过
        with pytest.raises(RuntimeError, match="supply interrupted"):
            # 等待 lifecycle.settle_supply 完成 test_financial_commit_supply_rollback_then_restart 此阶段的边界操作
            await lifecycle.settle_supply(attempt, confirmed_quota_eq=amount, at=NOW)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 financial_commit_supply_rollback_then_restart 准备 stored 场景数据
            stored = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request.request_id))
            # 核对 stored 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert stored is not None
            # 核对 stored.status 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert stored.status == "accounting_pending"
            # 为 financial_commit_supply_rollback_then_restart 准备 cap 场景数据
            cap = await db.scalar(
                select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == request.request_id)
            )
            # 为 financial_commit_supply_rollback_then_restart 准备 window 场景数据
            window = await db.scalar(
                select(AccountWindowReservation).where(AccountWindowReservation.request_id == request.request_id)
            )
            # 核对 cap、window 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert cap is not None and window is not None
            # 核对 cap.status、window.status 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert cap.status == window.status == "reserved"
        # This new lifecycle has no process-local state from either completed financial or failed supply transaction.
        restarted = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())
        # 为 financial_commit_supply_rollback_then_restart 准备 worker 场景数据
        worker = GatewayRecoveryWorker(restarted, FakeUpstream())
        # 为 financial_commit_supply_rollback_then_restart 准备 counts 场景数据
        counts = await worker.run_once(stale_before=NOW + timedelta(minutes=2), now=NOW + timedelta(minutes=3))
        assert counts["accounted"] == 0  # Durable normal tasks have their own lease/retry owner.
        # 为 financial_commit_supply_rollback_then_restart 准备 settlement 场景数据
        settlement = await GatewaySettlementWorker(restarted).run_once(now=NOW + timedelta(minutes=3))
        # 核对 settlement 满足 financial_commit_supply_rollback_then_restart 的预期契约
        assert settlement["succeeded"] == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 financial_commit_supply_rollback_then_restart 准备 stored 场景数据
            stored = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request.request_id))
            # 核对 stored 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert stored is not None
            # 核对 stored.status、stored.accumulated_quota_eq、amount 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert stored.status == "accounted" and stored.accumulated_quota_eq == amount
            # Each durable fact, debit and outbox record exists only once despite a real restart/replay.
            for model in (UsageRecord, QuotaTransaction):
                # 核对 db.scalar、select(…).select_from(…).where、model.request_id、reques… 满足 financial_commit_supply_rollb…
                assert (
                    await db.scalar(
                        select(func.count()).select_from(model).where(model.request_id == request.request_id)
                    )
                    == 1
                )
            # 为 financial_commit_supply_rollback_then_restart 准备 usage 场景数据
            usage = await db.scalar(select(UsageRecord).where(UsageRecord.request_id == request.request_id))
            # 核对 usage 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert usage is not None
            # 核对 db.scalar、select(…).select_from(…).where、OutboxEvent.aggregate_i… 满足 financial_commit_supply_rollback_…
            assert (
                await db.scalar(
                    select(func.count()).select_from(OutboxEvent).where(OutboxEvent.aggregate_id == str(usage.id))
                )
                == 1
            )
            # 为 financial_commit_supply_rollback_then_restart 准备 cap 场景数据
            cap = await db.scalar(
                select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == request.request_id)
            )
            # 为 financial_commit_supply_rollback_then_restart 准备 window 场景数据
            window = await db.scalar(
                select(AccountWindowReservation).where(AccountWindowReservation.request_id == request.request_id)
            )
            # 核对 cap、window 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert cap is not None and window is not None
            # 核对 cap.status、window.status 满足 financial_commit_supply_rollback_then_restart 的预期契约
            assert cap.status == window.status == "settled"
            # 核对 cap.settled_quota_eq、window.confirmed_quota_eq、amount 满足 financial_commit_supply_rollback_then_restart…
            assert cap.settled_quota_eq == window.confirmed_quota_eq == amount
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # The fixture drops only the owned random schema after connections are released.
        await engine.dispose()


@pytest.mark.asyncio
async def test_mysql_stale_claim_loses_to_live_terminal(settlement_schema: Any) -> None:
    """Use two MySQL transactions and the real recovery selector/write guard."""
    # 为 mysql_stale_claim_loses_to_live_terminal 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 mysql_stale_claim_loses_to_live_terminal 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 mysql_stale_claim_loses_to_live_terminal 准备 (lifecycle, request, _) 场景数据
        lifecycle, request, _ = await gateway_case(sessions)
        # 为 mysql_stale_claim_loses_to_live_terminal 准备 claimed 场景数据
        claimed = await lifecycle.recovery_candidates(stale_before=NOW + timedelta(minutes=1), limit=10)
        # 为 mysql_stale_claim_loses_to_live_terminal 准备 (request, attempt) 场景数据
        request, attempt = next(pair for pair in claimed if pair[0].request_id == request.request_id)
        # 核对 lifecycle.recovery_candidates、NOW、timedelta 满足 mysql_stale_claim_loses_to_live_terminal 的预期契约
        assert await lifecycle.recovery_candidates(stale_before=NOW + timedelta(minutes=1), limit=10) == ()
        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
        async with sessions() as db, db.begin():
            # 为 mysql_stale_claim_loses_to_live_terminal 准备 row 场景数据
            row = await db.scalar(
                select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id).with_for_update()
            )
            # 核对 row 满足 mysql_stale_claim_loses_to_live_terminal 的预期契约
            assert row is not None
            # 为 mysql_stale_claim_loses_to_live_terminal 准备 (row.status, row.version) 场景数据
            row.status, row.version = "succeeded", row.version + 1
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_stale_claim_loses_to_live_terminal 通过
        with pytest.raises(GatewayStateError, match="recovery_claim_lost"):
            # 等待 lifecycle.mark_unknown 完成 test_mysql_stale_claim_loses_to_live_terminal 此阶段的边界操作
            await lifecycle.mark_unknown(request, attempt, deadline_at=NOW + timedelta(hours=1), at=NOW)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 mysql_stale_claim_loses_to_live_terminal 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 核对 row 满足 mysql_stale_claim_loses_to_live_terminal 的预期契约
            assert row is not None
            # 核对 row.status 满足 mysql_stale_claim_loses_to_live_terminal 的预期契约
            assert row.status == "succeeded"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_mysql_stale_claim_loses_to_live_terminal 结束后继续占用该资源
        await engine.dispose()


# CR-07 留下的 deadline CHECK 疑点在真实 worker 和正式 MySQL DDL 下验证。
@pytest.mark.asyncio
@pytest.mark.parametrize("has_usage", [False, True])
async def test_mysql_unknown_recovery_clears_deadline(settlement_schema: Any, has_usage: bool) -> None:
    """Resolve unknown usage through the real recovery worker, quota ledger and supply repositories."""
    # 为 mysql_unknown_recovery_clears_deadline 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 mysql_unknown_recovery_clears_deadline 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 mysql_unknown_recovery_clears_deadline 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 等待 lifecycle.mark_unknown 完成 test_mysql_unknown_recovery_clears_deadline 此阶段的边界操作
        await lifecycle.mark_unknown(request, attempt, deadline_at=NOW + timedelta(hours=1), at=NOW)
        # 仅上游确定证据使用替身，领取、状态迁移和全部持久副作用均走真实实现。
        upstream = FakeUpstream()
        # 为 mysql_unknown_recovery_clears_deadline 准备 evidence 场景数据
        evidence = DispatchEvidence(
            payload={},
            first_byte_received=True,
            status_code=200,
            normalization=normalize_provider_usage(
                {"usage": {"prompt_tokens": 10, "completion_tokens": 5}},
                protocol="openai_chat",
            ),
        )
        # 保留 upstream.recovery_result 的实际执行结果，供 mysql_unknown_recovery_clears_deadline 核对行为
        upstream.recovery_result = RecoveryEvidence(
            RecoveryDisposition.USAGE_CONFIRMED if has_usage else RecoveryDisposition.NO_USAGE_CONFIRMED,
            evidence=evidence if has_usage else None,
        )
        # 为 mysql_unknown_recovery_clears_deadline 准备 counts 场景数据
        counts = await GatewayRecoveryWorker(lifecycle, upstream).run_once(
            stale_before=NOW + timedelta(minutes=1),
            now=NOW + timedelta(minutes=2),
        )
        # 核对 counts 满足 mysql_unknown_recovery_clears_deadline 的预期契约
        assert counts["recovered"] == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 mysql_unknown_recovery_clears_deadline 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 mysql_unknown_recovery_clears_deadline 准备 stored 场景数据
            stored = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request.request_id))
            # 核对 row、stored 满足 mysql_unknown_recovery_clears_deadline 的预期契约
            assert row is not None and stored is not None
            # 核对 row.status、has_usage 满足 mysql_unknown_recovery_clears_deadline 的预期契约
            assert row.status == ("succeeded" if has_usage else "failed_pre_first_byte")
            # 核对 row.unknown_usage_deadline_at、row.reconciliation_required 满足 mysql_unknown_recovery_clears_deadline 的预…
            assert row.unknown_usage_deadline_at is None and not row.reconciliation_required
            # 核对 stored.status、has_usage 满足 mysql_unknown_recovery_clears_deadline 的预期契约
            assert stored.status == ("accounted" if has_usage else "released")
            # 核对 int、has_usage、db.scalar、select(…).select_from(…).where、UsageReco… 满足 mysql_unknown_recovery_clears_dea…
            assert await db.scalar(
                select(func.count())
                .select_from(UsageRecord)
                .where(
                    UsageRecord.request_id == request.request_id,
                )
            ) == int(has_usage)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 所有连接关闭后才由夹具清理本次拥有的随机数据库。
        await engine.dispose()
