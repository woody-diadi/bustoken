"""Trusted tier evidence survives financial commit, cleanup failure and concurrent recovery."""

# 装配 asyncio 依赖，使 test_service_tier_recovery_mysql 使用标准接口完成其职责
import asyncio

# 装配 timedelta 依赖，使 test_service_tier_recovery_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_service_tier_recovery_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_service_tier_recovery_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_service_tier_recovery_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_service_tier_recovery_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_pricing，避免在本模块复制其规则
from app.domains.accounting.gateway_pricing import GatewayAttemptPricingService

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import DispatchEvidence, GatewayRecoveryWorker

# 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
from app.domains.accounting.gateway_settlement import GatewaySettlementWorker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.normalization，避免在本模块复制其规则
from app.domains.accounting.normalization import normalize_provider_usage

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaTransaction

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapReservation

# 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 service_tier_recovery_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 验证 downgrade_survives_cleanup_rollback_and_competing_workers 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_downgrade_survives_cleanup_rollback_and_competing_workers(settlement_schema, monkeypatch):
    # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 prepare 场景数据
    prepare = GatewayAttemptPricingService.prepare

    # 定义异步函数 priority_prepare，接收 self
    async def priority_prepare(self, **kwargs):
        # Change fixture admission input; all production price resolution and reserves remain real.
        return await prepare(self, **{**kwargs, "service_tier": "priority"})

    # 为 downgrade_survives_cleanup_rollback_and_competing_workers 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(GatewayAttemptPricingService, "prepare", priority_prepare)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 stored 场景数据
            stored = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 stored.pricing_snapshot 场景数据
            stored.pricing_snapshot = {**stored.pricing_snapshot, "response_tier_contract": "openai"}
            # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 request_row 场景数据
            request_row = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request.request_id))
            # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 request_row.client_type 场景数据
            request_row.client_type = "openai_chat"
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 evidence 场景数据
        evidence = DispatchEvidence(
            payload={},
            normalization=normalize_provider_usage(
                {"usage": {"prompt_tokens": 10, "completion_tokens": 5}}, protocol="openai_chat"
            ),
            first_byte_received=True,
            status_code=200,
            service_tier_observation={"tier": "default", "terminal": True, "conflict": False},
        )
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 (request, attempt) 场景数据
        request, attempt = await lifecycle.persist_attempt_evidence(
            request, attempt, evidence, at=NOW + timedelta(seconds=1)
        )
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 (request, attempt, amount) 场景数据
        request, attempt, amount = await lifecycle.account_usage(request, attempt, evidence, final_attempt=True, at=NOW)
        assert amount == Decimal("0.0000024")  # (10 × 0.4 + 5 × 1.6) / 1M × fixture contract 0.2
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(lifecycle, "_release_lease", AsyncMock(side_effect=RuntimeError("cleanup failed")))
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 downgrade_survives_cleanup_rollback_and_competing_workers 通过
        with pytest.raises(RuntimeError, match="cleanup failed"):
            # 等待 lifecycle.settle_supply 完成 test_downgrade_survives_cleanup_rollback_and_competing_workers 此阶段的边界操作
            await lifecycle.settle_supply(attempt, confirmed_quota_eq=amount, at=NOW)
        # 按此处筛选与映射规则准备 workers，限定后续处理的数据范围
        workers = [
            GatewayRecoveryWorker(SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace()), FakeUpstream())
            for _ in range(2)
        ]
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 recovery 场景数据
        recovery = await asyncio.gather(
            *(w.run_once(stale_before=NOW + timedelta(minutes=2), now=NOW + timedelta(minutes=3)) for w in workers)
        )
        # Trusted terminal evidence belongs to the durable normal queue, not legacy stale/unknown recovery.
        assert all(result["accounted"] == 0 for result in recovery)
        # 按此处筛选与映射规则准备 settlement_workers，限定后续处理的数据范围
        settlement_workers = [
            GatewaySettlementWorker(SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())) for _ in range(2)
        ]
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 settled 场景数据
        settled = await asyncio.gather(
            *(worker.run_once(now=NOW + timedelta(minutes=3)) for worker in settlement_workers)
        )
        # 核对 sum、result、settled 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
        assert sum(result["claimed"] for result in settled) == 1
        # 核对 sum、result、settled 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
        assert sum(result["succeeded"] for result in settled) == 1
        # 核对 all、result、settled 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
        assert all(result["retry"] == result["permanent"] == result["lost"] == 0 for result in settled)
        # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 replayed 场景数据
        replayed = await asyncio.gather(
            *(worker.run_once(now=NOW + timedelta(minutes=4)) for worker in settlement_workers)
        )
        # 核对 all、result、replayed 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
        assert all(result["claimed"] == 0 for result in replayed)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 stored 场景数据
            stored = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request.request_id))
            # 核对 stored.status 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
            assert stored.status == "accounted"
            # 核对 stored.accumulated_quota_eq、amount 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
            assert stored.accumulated_quota_eq == amount
            # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 usage 场景数据
            usage = await db.scalar(select(UsageRecord).where(UsageRecord.request_id == request.request_id))
            # 核对 usage.normalized_service_tier 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
            assert usage.normalized_service_tier == "default"
            # 核对 usage.evidence_snapshot 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
            assert usage.evidence_snapshot["service_tier"]["reason"] == "trusted_downgrade"
            # 逐轮处理 UsageRecord、QuotaTransaction，使 test_downgrade_survives_cleanup_rollback_and_competing_workers 按声明的范围…
            for model in (UsageRecord, QuotaTransaction):
                # 核对 db.scalar、select(…).select_from(…).where、model.request_id、reques… 满足 downgrade_survives_cleanup_ro…
                assert (
                    await db.scalar(
                        select(func.count()).select_from(model).where(model.request_id == request.request_id)
                    )
                    == 1
                )
            # 逐轮处理 ProviderUsageCapReservation、AccountWindowReservation，使 test_downgrade_survives_cleanup_rollback_and_…
            for model, field in (
                (ProviderUsageCapReservation, "settled_quota_eq"),
                (AccountWindowReservation, "confirmed_quota_eq"),
            ):
                # 为 downgrade_survives_cleanup_rollback_and_competing_workers 准备 row 场景数据
                row = await db.scalar(select(model).where(model.request_id == request.request_id))
                # 核对 row.status 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
                assert row.status == "settled"
                # 核对 amount、getattr、row、field 满足 downgrade_survives_cleanup_rollback_and_competing_workers 的预期契约
                assert getattr(row, field) == amount
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_downgrade_survives_cleanup_rollback_and_competing_workers 结束后继续占用该资源
        await engine.dispose()
