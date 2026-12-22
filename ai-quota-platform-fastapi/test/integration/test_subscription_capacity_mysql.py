"""Run quota polling, capacity sampling and delayed settlement against real MySQL constraints."""

# Only HTTP transport is simulated; the account, observations, usage facts and estimator use real SQL.
import asyncio

# 装配 timedelta 依赖，使 test_subscription_capacity_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_subscription_capacity_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_subscription_capacity_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import delete, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import SubscriptionBillingCycle

# 复用真实实现 app.domains.supply.capacity_estimation，避免在本模块复制其规则
from app.domains.supply.capacity_estimation import finalize_pending_capacities

# 复用真实实现 app.domains.supply.capacity_models，避免在本模块复制其规则
from app.domains.supply.capacity_models import SubscriptionCapacityCycle, SubscriptionCapacityEstimate

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountQuotaWindow, ProviderAccount, ProviderQuotaSource

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import QuotaSourceValidator, worker

# 复用真实实现 app.domains.supply.quota_runtime.fakes，避免在本模块复制其规则
from app.domains.supply.quota_runtime.fakes import FakeQuotaTransport, StaticHostResolver, fake_quota_response

# 复用真实实现 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import db_datetime, utc_now

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


async def test_polling_capacity_and_concurrent_finalization(monkeypatch: pytest.MonkeyPatch) -> None:
    """A 30% sample finalizes once, while 100% waits for actual in-flight request settlement."""
    # The owned temporary schema includes delivered commercial/accounting constraints and inert fixture facts.
    with temporary_acceptance_schema() as schema:
        # 为 polling_capacity_and_concurrent_finalization 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 polling_capacity_and_concurrent_finalization 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 polling_capacity_and_concurrent_finalization 准备 start 场景数据
        start = utc_now() - timedelta(minutes=10)
        # 为 polling_capacity_and_concurrent_finalization 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # Supply explicit observed timestamps so cutoff assertions do not rely on sleeps or CPU scheduling.
        transport = FakeQuotaTransport(
            [
                fake_quota_response(
                    {"total": 100, "remaining": remaining, "unit": "credits"},
                    observed_at=start + timedelta(minutes=minute),
                )
                for remaining, minute in [(100, 0), (70, 2), (0, 4)]
            ]
        )
        # 为 polling_capacity_and_concurrent_finalization 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "_transport", lambda: transport)
        # 为 polling_capacity_and_concurrent_finalization 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(
            worker,
            "_source_validator",
            lambda _transport: QuotaSourceValidator(StaticHostResolver({"quota.example.test": ("93.184.216.34",)})),
        )
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 polling_capacity_and_concurrent_finalization 准备 account 场景数据
                account = await db.get(ProviderAccount, 3101)
                # The shared regression fixture is deliberately disabled; activate only this isolated account.
                account.manual_status = "enabled"
                # 为 polling_capacity_and_concurrent_finalization 准备 account.availability_mode 场景数据
                account.availability_mode = "prepaid_balance"
                # 为 polling_capacity_and_concurrent_finalization 准备 account.subscription_product_id 场景数据
                account.subscription_product_id = 5001
                # Start with no legacy fixture windows so the first HTTP response owns the complete baseline.
                await db.execute(delete(AccountQuotaWindow).where(AccountQuotaWindow.account_id == account.id))
                # 为 polling_capacity_and_concurrent_finalization 准备 source 场景数据
                source = ProviderQuotaSource(
                    enterprise_id=1,
                    scope="enterprise",
                    scope_key="enterprise:1",
                    provider_id=1001,
                    provider_scope_key="enterprise:1",
                    name="Isolated capacity query",
                    resource_mode="prepaid_balance",
                    acquisition_mode="active_http",
                    request_config={
                        "method": "GET",
                        "url": "https://quota.example.test/v1",
                        "headers": {},
                        "auth_scheme": "none",
                    },
                    response_mapping={
                        "balance:credits.limit_value": {"path": "$.total"},
                        "balance:credits.remaining_value": {"path": "$.remaining"},
                        "balance:credits.unit": {"path": "$.unit"},
                    },
                    host_allowlist={"hosts": ["quota.example.test"]},
                    enabled=True,
                    poll_enabled=False,
                    verification_status="verified",
                    verified_at=db_datetime(start),
                    version=1,
                )
                # 通过 db.add 维护 test_polling_capacity_and_concurrent_finalization 的阶段集合，使后续成员处理基于最新状态
                db.add(source)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 polling_capacity_and_concurrent_finalization 准备 (account.quota_source_id, account.quota_source_scop…
                account.quota_source_id, account.quota_source_scope_key = source.id, "enterprise:1"
                # 为 polling_capacity_and_concurrent_finalization 准备 account.capacity_estimation_config 场景数据
                account.capacity_estimation_config = {
                    "enabled": True,
                    "window_type": "balance",
                    "native_resource_code": "credits",
                }
                # Create one currently applicable commercial cycle without altering historical usage amounts.
                cycle = clone(
                    await db.get(SubscriptionBillingCycle, 8501),
                    cycle_no=2,
                    period_start=db_datetime(start - timedelta(minutes=1)),
                    period_end=db_datetime(start + timedelta(days=30)),
                    # The late-usage grace follows this new commercial period, not the historical fixture's date.
                    late_arrival_grace_until=db_datetime(start + timedelta(days=31)),
                    status="open",
                    closed_at=None,
                    closed_by_user_id=None,
                )
                # 通过 db.add 维护 test_polling_capacity_and_concurrent_finalization 的阶段集合，使后续成员处理基于最新状态
                db.add(cycle)
            # The production manual-query path establishes the estimator baseline in the same commit as quota.
            baseline = await worker.fetch_account_quota(account_id=3101, enterprise_id=1, reason="manual")
            # 核对 baseline.result.status.value 满足 polling_capacity_and_concurrent_finalization 的预期契约
            assert baseline.result.status.value in {"succeeded", "partial"}, str(baseline.result)
            # Assert the production projection and estimator agree on the first durable observation.
            async with sessions() as db:
                # 为 polling_capacity_and_concurrent_finalization 准备 window 场景数据
                window = await db.scalar(
                    select(AccountQuotaWindow).where(
                        AccountQuotaWindow.account_id == 3101, AccountQuotaWindow.window_type == "balance"
                    )
                )
                # 核对 db.scalar、select、SubscriptionCapacityCycle 满足 polling_capacity_and_concurrent_finalization 的预期契约
                assert await db.scalar(select(SubscriptionCapacityCycle)) is not None, (
                    baseline,
                    {column.key: getattr(window, column.key) for column in window.__table__.columns}
                    if window is not None
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else None,
                )
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 polling_capacity_and_concurrent_finalization 准备 template_attempt 场景数据
                template_attempt = await db.get(ProviderAttempt, 7002)
                # 为 polling_capacity_and_concurrent_finalization 准备 template_usage 场景数据
                template_usage = await db.get(UsageRecord, 7401)
                # 为 polling_capacity_and_concurrent_finalization 准备 first 场景数据
                first = clone(
                    template_attempt, attempt_no=2, dispatch_started_at=db_datetime(start + timedelta(minutes=1))
                )
                # 通过 db.add 维护 test_polling_capacity_and_concurrent_finalization 的阶段集合，使后续成员处理基于最新状态
                db.add(first)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 通过 db.add 维护 test_polling_capacity_and_concurrent_finalization 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    clone(
                        template_usage,
                        provider_attempt_id=first.id,
                        fact_key="capacity-sample-first",
                        quota_eq_amount=Decimal(30),
                    )
                )
                # Keep the second attempt dispatched but unsettled until the fourth-band observation arrives.
                pending = clone(
                    template_attempt,
                    attempt_no=3,
                    status="dispatching",
                    terminal_at=None,
                    dispatch_started_at=db_datetime(start + timedelta(minutes=3)),
                )
                # 通过 db.add 维护 test_polling_capacity_and_concurrent_finalization 的阶段集合，使后续成员处理基于最新状态
                db.add(pending)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 为 polling_capacity_and_concurrent_finalization 准备 pending_id 场景数据
                pending_id = pending.id
            # 等待 worker.fetch_account_quota 完成 test_polling_capacity_and_concurrent_finalization 此阶段的边界操作
            await worker.fetch_account_quota(account_id=3101, enterprise_id=1, reason="manual")
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 polling_capacity_and_concurrent_finalization 准备 first_estimate 场景数据
                first_estimate = await db.scalar(select(SubscriptionCapacityEstimate))
                # 核对 first_estimate.threshold_percent、first_estimate.status 满足 polling_capacity_and_concurrent_finaliza…
                assert first_estimate.threshold_percent == 25 and first_estimate.status == "ready"
                # 核对 first_estimate.estimated_total_quota_eq、Decimal 满足 polling_capacity_and_concurrent_finalization 的预…
                assert first_estimate.estimated_total_quota_eq == Decimal(100)
            # Exhaustion reserves a durable 100% slot; the unsettled attempt prevents premature finalization.
            await worker.fetch_account_quota(account_id=3101, enterprise_id=1, reason="manual")
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 polling_capacity_and_concurrent_finalization 准备 final 场景数据
                final = await db.scalar(
                    select(SubscriptionCapacityEstimate).where(SubscriptionCapacityEstimate.threshold_percent == 100)
                )
                # 核对 final.status、final.pending_attempts 满足 polling_capacity_and_concurrent_finalization 的预期契约
                assert final.status == "pending" and final.pending_attempts == 1
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as db:
                # 为 polling_capacity_and_concurrent_finalization 准备 pending 场景数据
                pending = await db.get(ProviderAttempt, pending_id)
                # 为 polling_capacity_and_concurrent_finalization 准备 (pending.status, pending.terminal_at) 场景数据
                pending.status, pending.terminal_at = "succeeded", db_datetime(start + timedelta(minutes=5))
                # 通过 db.add 维护 test_polling_capacity_and_concurrent_finalization 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    clone(
                        await db.get(UsageRecord, 7401),
                        provider_attempt_id=pending_id,
                        fact_key="capacity-sample-final",
                        quota_eq_amount=Decimal(50),
                    )
                )
            # Two real workers serialize on the account and cannot duplicate the completed band.
            await asyncio.gather(finalize_pending_capacities(sessions), finalize_pending_capacities(sessions))
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 按查询约定提取 results，让后续逻辑区分空结果和实际记录
                results = (
                    await db.scalars(select(SubscriptionCapacityEstimate).order_by(SubscriptionCapacityEstimate.id))
                ).all()
                # 核对 results[索引].status、len、results 满足 polling_capacity_and_concurrent_finalization 的预期契约
                assert len(results) == 2 and results[1].status == "ready"
                # 核对 results[索引].sample_quota_eq、results[索引].estimated_total_quota_eq… 满足 polling_capacity_and_concurre…
                assert results[1].sample_quota_eq == Decimal(80) and results[1].estimated_total_quota_eq == Decimal(80)
            # Exhausted accounts still use the ordinary poll pass for pending settlement, without extra scheduling.
            assert await worker.run_account_quota_poll_pass() == 0
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Dispose pools before the guarded fixture drops its own random database.
            await engine.dispose()
