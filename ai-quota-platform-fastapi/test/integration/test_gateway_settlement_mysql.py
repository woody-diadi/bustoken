"""P5 evidence atomicity, immediate consumption, retained liability and independent fencing."""

# 装配 UTC, timedelta 依赖，使 test_gateway_settlement_mysql 使用标准接口完成其职责
from datetime import UTC, timedelta

# 装配 Decimal 依赖，使 test_gateway_settlement_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 Any 依赖，使 test_gateway_settlement_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_settlement_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_gateway_settlement_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import DispatchEvidence, GatewayStateError

# 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
from app.domains.accounting.gateway_settlement import GatewaySettlementWorker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapReservation

# 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 gateway_settlement_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 定义函数 evidence，封装此处处理步骤
def evidence() -> DispatchEvidence:
    # 将 DispatchEvidence、normalize_provider_usage 交还调用方，作为 evidence 的处理结果
    return DispatchEvidence(
        payload={},
        first_byte_received=True,
        status_code=200,
        normalization=normalize_provider_usage(
            {"usage": {"prompt_tokens": 10000, "completion_tokens": 5000}}, protocol="openai_chat"
        ),
    )


# 验证 atomic_handoff_retains_actual_then_consumes_without_stale_wait 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_atomic_handoff_retains_actual_then_consumes_without_stale_wait(settlement_schema: Any) -> None:
    # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 lifecycle.defer_settlement 场景数据
        lifecycle.defer_settlement = True
        # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 (request, attempt) 场景数据
        request, attempt = await lifecycle.persist_attempt_evidence(
            request, attempt, evidence(), at=NOW + timedelta(seconds=1)
        )
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 quota 场景数据
            quota = await db.get(QuotaReservation, row.quota_reservation_id)
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 cap 场景数据
            cap = await db.scalar(
                select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == request.request_id)
            )
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 window 场景数据
            window = await db.scalar(
                select(AccountWindowReservation).where(AccountWindowReservation.request_id == request.request_id)
            )
            # 核对 row.settlement_status、row.settlement_lease_until 满足 atomic_handoff_retains_actual_then_consumes_withou…
            assert row.settlement_status == "pending" and row.settlement_lease_until is None
            # 核对 quota.remaining_reserved_quota_eq、row.estimated_quota_eq 满足 atomic_handoff_retains_actual_then_consume…
            assert quota.remaining_reserved_quota_eq > row.estimated_quota_eq
            # 核对 cap.authorized_quota_eq、window.estimated_quota_eq、quota.remainin… 满足 atomic_handoff_retains_actual_the…
            assert cap.authorized_quota_eq == window.estimated_quota_eq == quota.remaining_reserved_quota_eq
            # 核对 window.settlement_quality 满足 atomic_handoff_retains_actual_then_consumes_without_stale_wait 的预期契约
            assert window.settlement_quality == "pending"
            # 核对 quota.estimate_snapshot 满足 atomic_handoff_retains_actual_then_consumes_without_stale_wait 的预期契约
            assert quota.estimate_snapshot["pending_settlement"] is True
            # 核对 db.scalar、select(…).select_from(…).where、UsageRecord.request_id、… 满足 atomic_handoff_retains_actual_the…
            assert (
                await db.scalar(
                    select(func.count()).select_from(UsageRecord).where(UsageRecord.request_id == request.request_id)
                )
                == 0
            )

        # 复用真实实现 app.domains.reservation_worker，避免在本模块复制其规则
        from app.domains.reservation_worker import _Candidate, _expire_one_reservation

        # 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
        from app.domains.supply.scheduler_runtime.contracts import WindowBucket, WindowType

        # 复用真实实现 app.domains.supply.scheduler_runtime.repository，避免在本模块复制其规则
        from app.domains.supply.scheduler_runtime.repository import SqlAlchemyWindowReservationRepository

        # 逐轮处理 QuotaReservation、quota、ProviderUsageCapReservation、cap、Accoun…，使 test_atomic_handoff_retains_actual_then…
        for model, held in (
            (QuotaReservation, quota),
            (ProviderUsageCapReservation, cap),
            (AccountWindowReservation, window),
        ):
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 candidate 场景数据
            candidate = _Candidate(
                held.id,
                1,
                request.request_id,
                attempt_no=1,
                quota_account_id=quota.quota_account_id if model is QuotaReservation else None,
            )
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 核对 _expire_one_reservation、db、model、candidate、NOW 满足 atomic_handoff_retains_actual_then_consumes_with…
                assert not await _expire_one_reservation(db, model, candidate, now=NOW + timedelta(days=10))
        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
        async with sessions() as db, db.begin():
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 usage 场景数据
            usage = await SqlAlchemyWindowReservationRepository(db).window_usage(
                scope_key=window.scope_key,
                account_id=window.account_id,
                window_type=WindowType(window.window_type),
                bucket=WindowBucket(
                    window.window_started_at.replace(tzinfo=UTC), window.window_ends_at.replace(tzinfo=UTC)
                ),
                now=NOW + timedelta(days=10),
            )
            # 核对 usage.reserved、window.estimated_quota_eq 满足 atomic_handoff_retains_actual_then_consumes_without_stale_…
            assert usage.reserved >= window.estimated_quota_eq
        # Producer switch rollback must leave existing durable jobs consumable by a fresh process.
        restarted = SqlAlchemyGatewayLifecycle(sessions, redis=None, defer_settlement=False)
        # 保留 result 的实际执行结果，供 atomic_handoff_retains_actual_then_consumes_without_stale_wait 核对行为
        result = await GatewaySettlementWorker(restarted).run_once(now=NOW + timedelta(seconds=2))
        # 核对 result 满足 atomic_handoff_retains_actual_then_consumes_without_stale_wait 的预期契约
        assert result["succeeded"] == 1
        # 核对 GatewaySettlementWorker(…).run_once、GatewaySettlementWorker、rest… 满足 atomic_handoff_retains_actual_then_co…
        assert (await GatewaySettlementWorker(restarted).run_once(now=NOW + timedelta(seconds=3)))["claimed"] == 0
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 quota 场景数据
            quota = await db.get(QuotaReservation, row.quota_reservation_id)
            # 为 atomic_handoff_retains_actual_then_consumes_without_stale_wait 准备 stored 场景数据
            stored = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request.request_id))
            # 核对 row.settlement_status、stored.status 满足 atomic_handoff_retains_actual_then_consumes_without_stale_wait …
            assert row.settlement_status == "completed" and stored.status == "accounted"
            # 核对 quota.remaining_reserved_quota_eq 满足 atomic_handoff_retains_actual_then_consumes_without_stale_wait 的预…
            assert quota.remaining_reserved_quota_eq == 0
            # 核对 quota.estimate_snapshot 满足 atomic_handoff_retains_actual_then_consumes_without_stale_wait 的预期契约
            assert quota.estimate_snapshot["pending_settlement"] is False
            # 核对 db.scalar、select(…).select_from(…).where、UsageRecord.request_id、… 满足 atomic_handoff_retains_actual_the…
            assert (
                await db.scalar(
                    select(func.count()).select_from(UsageRecord).where(UsageRecord.request_id == request.request_id)
                )
                == 1
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_atomic_handoff_retains_actual_then_consumes_without_stale_wait 结束后继续占用该资源
        await engine.dispose()


# 验证 handoff_failure_rolls_back_evidence_and_pending_together 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_handoff_failure_rolls_back_evidence_and_pending_together(
    settlement_schema: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 为 handoff_failure_rolls_back_evidence_and_pending_together 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 handoff_failure_rolls_back_evidence_and_pending_together 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 handoff_failure_rolls_back_evidence_and_pending_together 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 handoff_failure_rolls_back_evidence_and_pending_together 准备 lifecycle.defer_settlement 场景数据
        lifecycle.defer_settlement = True
        # 为 handoff_failure_rolls_back_evidence_and_pending_together 准备 hook 场景数据
        hook = lifecycle._handoff_terminal

        # 定义异步函数 fail_after_liability，封装此处处理步骤
        async def fail_after_liability(*args, **kwargs):
            # 等待 hook 完成 fail_after_liability 此阶段的边界操作
            await hook(*args, **kwargs)
            # 终止 fail_after_liability 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("handoff rollback")

        # 为 handoff_failure_rolls_back_evidence_and_pending_together 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(lifecycle, "_handoff_terminal", fail_after_liability)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 handoff_failure_rolls_back_evidence_and_pending_together 通过
        with pytest.raises(RuntimeError, match="handoff rollback"):
            # 等待 lifecycle.persist_attempt_evidence 完成 test_handoff_failure_rolls_back_evidence_and_pending_together 此阶…
            await lifecycle.persist_attempt_evidence(request, attempt, evidence(), at=NOW + timedelta(seconds=1))
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 handoff_failure_rolls_back_evidence_and_pending_together 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 handoff_failure_rolls_back_evidence_and_pending_together 准备 quota 场景数据
            quota = await db.get(QuotaReservation, row.quota_reservation_id)
            # 核对 row.raw_usage_snapshot、row.settlement_status 满足 handoff_failure_rolls_back_evidence_and_pending_togeth…
            assert row.raw_usage_snapshot is None and row.settlement_status is None
            # 核对 row.status、quota.remaining_reserved_quota_eq、row.estimated_quota… 满足 handoff_failure_rolls_back_eviden…
            assert row.status == "dispatching" and quota.remaining_reserved_quota_eq == row.estimated_quota_eq
            # 核对 quota.estimate_snapshot.get 满足 handoff_failure_rolls_back_evidence_and_pending_together 的预期契约
            assert not quota.estimate_snapshot.get("pending_settlement")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_handoff_failure_rolls_back_evidence_and_pending_together 结束后继续占用该资源
        await engine.dispose()


# 验证 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility(
    settlement_schema: Any,
) -> None:
    # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 (lifecycle, request, attempt…
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 lifecycle.defer_settlement 场…
        lifecycle.defer_settlement = True
        # 等待 lifecycle.persist_attempt_evidence 完成 test_claim_expiry_fences_old_worker_and_permanent_failure_retains_re…
        await lifecycle.persist_attempt_evidence(request, attempt, evidence(), at=NOW + timedelta(seconds=1))
        # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 worker 场景数据
        worker = GatewaySettlementWorker(lifecycle)
        # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 first 场景数据
        first = (await worker.claim(now=NOW + timedelta(seconds=2), limit=1))[0]
        # 核对 worker.claim、NOW、timedelta 满足 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility …
        assert await worker.claim(now=NOW + timedelta(seconds=3), limit=1) == []
        # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 second 场景数据
        second = (await worker.claim(now=NOW + timedelta(minutes=3), limit=1))[0]
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 通过
        with pytest.raises(GatewayStateError, match="recovery_claim_lost"):
            # 等待 lifecycle.resume_accounting 完成 test_claim_expiry_fences_old_worker_and_permanent_failure_retains_respo…
            await lifecycle.resume_accounting(first.request, first.attempt, at=NOW + timedelta(minutes=3))
        # 核对 worker.failed、first、RuntimeError、NOW 满足 claim_expiry_fences_old_worker_and_permanent_failure_retains_respo…
        assert await worker.failed(first, RuntimeError("stale failure"), now=NOW) == "lost"
        # 核对 worker.failed、second、GatewayStateError、NOW 满足 claim_expiry_fences_old_worker_and_permanent_failure_retains…
        assert await worker.failed(second, GatewayStateError("accounting_evidence_invalid"), now=NOW) == "permanent"
        # 核对 worker.claim、NOW、timedelta 满足 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility …
        assert await worker.claim(now=NOW + timedelta(days=1), limit=1) == []
        # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 backlog 场景数据
        backlog = await worker.backlog(now=NOW + timedelta(days=1))
        # 核对 backlog 满足 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 的预期契约
        assert backlog["permanent_tasks"] >= 1 and backlog["oldest_pending_seconds"] > 0
        # 核对 Decimal、backlog 满足 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 的预期契约
        assert Decimal(backlog["pending_quota_eq"]) > 0
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 准备 quota 场景数据
            quota = await db.get(QuotaReservation, row.quota_reservation_id)
            # 核对 row.settlement_attempts、row.settlement_last_error 满足 claim_expiry_fences_old_worker_and_permanent_fail…
            assert row.settlement_attempts == 2 and row.settlement_last_error == "accounting_evidence_invalid"
            # 核对 quota.remaining_reserved_quota_eq、row.estimated_quota_eq 满足 claim_expiry_fences_old_worker_and_permane…
            assert quota.remaining_reserved_quota_eq > row.estimated_quota_eq
            # 核对 quota.estimate_snapshot 满足 claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility…
            assert quota.estimate_snapshot["pending_settlement"] is True
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_claim_expiry_fences_old_worker_and_permanent_failure_retains_responsibility 结…
        await engine.dispose()


# 验证 supply_failure_retries_after_financial_commit_without_double_charge 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_supply_failure_retries_after_financial_commit_without_double_charge(
    settlement_schema: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 为 supply_failure_retries_after_financial_commit_without_double_charge 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 supply_failure_retries_after_financial_commit_without_double_charge 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 supply_failure_retries_after_financial_commit_without_double_charge 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 supply_failure_retries_after_financial_commit_without_double_charge 准备 lifecycle.defer_settlement 场景数据
        lifecycle.defer_settlement = True
        # 等待 lifecycle.persist_attempt_evidence 完成 test_supply_failure_retries_after_financial_commit_without_double_ch…
        await lifecycle.persist_attempt_evidence(request, attempt, evidence(), at=NOW + timedelta(seconds=1))
        # 为 supply_failure_retries_after_financial_commit_without_double_charge 准备 original 场景数据
        original = lifecycle.settle_supply
        # 为 supply_failure_retries_after_financial_commit_without_double_charge 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(lifecycle, "settle_supply", AsyncMock(side_effect=RuntimeError("temporary supply failure")))
        # 为 supply_failure_retries_after_financial_commit_without_double_charge 准备 worker 场景数据
        worker = GatewaySettlementWorker(lifecycle)
        # 核对 worker.run_once、NOW、timedelta 满足 supply_failure_retries_after_financial_commit_without_double_charge 的预期契约
        assert (await worker.run_once(now=NOW + timedelta(seconds=2)))["retry"] == 1
        # 核对 worker.run_once、NOW、timedelta 满足 supply_failure_retries_after_financial_commit_without_double_charge 的预期契约
        assert (await worker.run_once(now=NOW + timedelta(seconds=3)))["claimed"] == 0
        # 为 supply_failure_retries_after_financial_commit_without_double_charge 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(lifecycle, "settle_supply", original)
        # 核对 worker.run_once、NOW、timedelta 满足 supply_failure_retries_after_financial_commit_without_double_charge 的预期契约
        assert (await worker.run_once(now=NOW + timedelta(seconds=5)))["succeeded"] == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 supply_failure_retries_after_financial_commit_without_double_charge 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 核对 row.settlement_attempts、row.settlement_last_error 满足 supply_failure_retries_after_financial_commit_wit…
            assert row.settlement_attempts == 2 and row.settlement_last_error is None
            # 核对 db.scalar、select(…).select_from(…).where、UsageRecord.request_id、… 满足 supply_failure_retries_after_fina…
            assert (
                await db.scalar(
                    select(func.count()).select_from(UsageRecord).where(UsageRecord.request_id == request.request_id)
                )
                == 1
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_supply_failure_retries_after_financial_commit_without_double_charge 结束后继续占用该资源
        await engine.dispose()


# 验证 responses_continuation_visible_before_accounting 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_responses_continuation_visible_before_accounting(settlement_schema: Any) -> None:

    # 复用真实实现 app.domains.accounting.response_affinity，避免在本模块复制其规则
    from app.domains.accounting.response_affinity import continuation_route

    # 为 responses_continuation_visible_before_accounting 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 responses_continuation_visible_before_accounting 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 responses_continuation_visible_before_accounting 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 responses_continuation_visible_before_accounting 准备 lifecycle.defer_settlement 场景数据
        lifecycle.defer_settlement = True
        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
        async with sessions() as db, db.begin():
            # 为 responses_continuation_visible_before_accounting 准备 row 场景数据
            row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 responses_continuation_visible_before_accounting 准备 req 场景数据
            req = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request.request_id))
            # 为 responses_continuation_visible_before_accounting 准备 req.client_type 场景数据
            req.client_type = "openai_responses"
            # 为 responses_continuation_visible_before_accounting 准备 row.pricing_snapshot 场景数据
            row.pricing_snapshot = {
                **row.pricing_snapshot,
                "response_store": True,
                "credential_identity": "credential-frozen",
                "endpoint_identity": "endpoint-frozen",
            }
        # 为 responses_continuation_visible_before_accounting 准备 terminal 场景数据
        terminal = DispatchEvidence(
            payload={"id": "resp_p5_pending", "status": "completed"},
            first_byte_received=True,
            status_code=200,
            normalization=normalize_provider_usage(
                {"id": "resp_p5_pending", "usage": {"input_tokens": 1000, "output_tokens": 500}},
                protocol="openai_responses",
            ),
        )
        # 等待 lifecycle.persist_attempt_evidence 完成 test_responses_continuation_visible_before_accounting 此阶段的边界操作
        await lifecycle.persist_attempt_evidence(request, attempt, terminal, at=NOW + timedelta(seconds=1))
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 responses_continuation_visible_before_accounting 准备 route 场景数据
            route = await continuation_route(
                db, enterprise_id=1, access_key_id=40, previous_response_id="resp_p5_pending"
            )
            # 核对 route、attempt.provider_account_id 满足 responses_continuation_visible_before_accounting 的预期契约
            assert route is not None and route["provider_account_id"] == attempt.provider_account_id
            # 核对 route 满足 responses_continuation_visible_before_accounting 的预期契约
            assert route["credential_identity"] == "credential-frozen"
            # 核对 db.scalar、select(…).select_from(…).where、UsageRecord.request_id、… 满足 responses_continuation_visible_be…
            assert (
                await db.scalar(
                    select(func.count()).select_from(UsageRecord).where(UsageRecord.request_id == request.request_id)
                )
                == 0
            )
        # 核对 GatewaySettlementWorker(…).run_once、GatewaySettlementWorker、life… 满足 responses_continuation_visible_before…
        assert (await GatewaySettlementWorker(lifecycle).run_once(now=NOW + timedelta(seconds=2)))["succeeded"] == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_responses_continuation_visible_before_accounting 结束后继续占用该资源
        await engine.dispose()


# 验证 background_replay_does_not_reclassify_cancelled_payload_as_success 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_background_replay_does_not_reclassify_cancelled_payload_as_success(
    settlement_schema: Any, monkeypatch: pytest.MonkeyPatch
) -> None:

    # 装配 replace 依赖，使 test_background_replay_does_not_reclassify_cancelled_payload_as_success 使用标准接口完成其职责
    from dataclasses import replace

    # 为 background_replay_does_not_reclassify_cancelled_payload_as_success 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 background_replay_does_not_reclassify_cancelled_payload_as_success 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 background_replay_does_not_reclassify_cancelled_payload_as_success 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 background_replay_does_not_reclassify_cancelled_payload_as_success 准备 lifecycle.defer_settlement 场景数据
        lifecycle.defer_settlement = True
        # 为 background_replay_does_not_reclassify_cancelled_payload_as_success 准备 remember 场景数据
        remember = AsyncMock(wraps=lifecycle._remember_successful_route)
        # 为 background_replay_does_not_reclassify_cancelled_payload_as_success 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(lifecycle, "_remember_successful_route", remember)
        # 为 background_replay_does_not_reclassify_cancelled_payload_as_success 准备 cancelled 场景数据
        cancelled = replace(evidence(), cancelled_upstream=True, payload={"status": "incomplete"})
        # 等待 lifecycle.persist_attempt_evidence 完成 test_background_replay_does_not_reclassify_cancelled_payload_as_succ…
        await lifecycle.persist_attempt_evidence(request, attempt, cancelled, at=NOW + timedelta(seconds=1))
        # 核对 remember.await_args.args[索引].cancelled_upstream、remember.await_c… 满足 background_replay_does_not_reclassify…
        assert remember.await_count == 1 and remember.await_args.args[3].cancelled_upstream
        # 核对 GatewaySettlementWorker(…).run_once、GatewaySettlementWorker、life… 满足 background_replay_does_not_reclassify…
        assert (await GatewaySettlementWorker(lifecycle).run_once(now=NOW + timedelta(seconds=2)))["succeeded"] == 1
        # Recovery reconstructs usage without the original response payload. Its defaults cannot
        # override the eligibility decision made using the original evidence in the handoff transaction.
        assert remember.await_count == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_background_replay_does_not_reclassify_cancelled_payload_as_success 结束后继续占用该资源
        await engine.dispose()
