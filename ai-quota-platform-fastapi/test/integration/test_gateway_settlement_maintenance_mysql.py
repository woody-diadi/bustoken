"""Privileged, audited manual requeue without resetting generations or financial responsibility."""

# 装配 timedelta 依赖，使 test_gateway_settlement_maintenance_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Any 依赖，使 test_gateway_settlement_maintenance_mysql 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_gateway_settlement_maintenance_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid 依赖，使 test_gateway_settlement_maintenance_mysql 使用标准接口完成其职责
import uuid

# 装配 pytest 依赖，使 test_gateway_settlement_maintenance_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError

# 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
from app.domains.accounting.gateway_settlement import GatewaySettlementWorker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.accounting.settlement_maintenance，避免在本模块复制其规则
from app.domains.accounting.settlement_maintenance import (
    inspect_settlement,
    list_permanent_settlements,
    retry_permanent_settlement,
)

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

# 复用真实实现 test.integration.test_gateway_settlement_mysql，避免在本模块复制其规则
from test.integration.test_gateway_settlement_mysql import evidence

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 gateway_settlement_maintenance_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 定义异步函数 _case，接收 sessions, role, active
async def _case(sessions: Any, *, role: str = "admin", active: bool = True) -> tuple[Any, ...]:
    # 为 _case 准备 (lifecycle, request, attempt) 场景数据
    lifecycle, request, attempt = await gateway_case(sessions)
    # 为 _case 准备 lifecycle.defer_settlement 场景数据
    lifecycle.defer_settlement = True
    # 等待 lifecycle.persist_attempt_evidence 完成 _case 此阶段的边界操作
    await lifecycle.persist_attempt_evidence(request, attempt, evidence(), at=NOW + timedelta(seconds=1))
    # 为 _case 准备 worker 场景数据
    worker = GatewaySettlementWorker(lifecycle)
    # 为 _case 准备 claim 场景数据
    claim = (await worker.claim(now=NOW + timedelta(seconds=2), limit=1))[0]
    # 核对 worker.failed、claim、GatewayStateError、NOW、timedelta 满足 _case 的预期契约
    assert (
        await worker.failed(claim, GatewayStateError("accounting_evidence_invalid"), now=NOW + timedelta(seconds=2))
        == "permanent"
    )
    # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
    async with sessions() as db, db.begin():
        # 为 _case 准备 actor 场景数据
        actor = User(
            username="settlement-maintenance-" + uuid.uuid4().hex,
            password_hash="unused-test-identity",
            role=role,
            is_active=active,
        )
        # 通过 db.add 维护 _case 的阶段集合，使后续成员处理基于最新状态
        db.add(actor)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 _case 准备 row 场景数据
        row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
        # 将 lifecycle、claim、row.id、row.version、actor.id 交还调用方，作为 _case 的处理结果
        return lifecycle, claim, row.id, row.version, actor.id


# 验证 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion(
    settlement_schema, monkeypatch
):
    # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "GATEWAY_SETTLEMENT_MAX_ATTEMPTS", 1)
    # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 (lifecycle, old_clai…
        lifecycle, old_claim, attempt_id, version, actor_id = await _case(sessions)
        # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 before 场景数据
        before = await inspect_settlement(sessions, enterprise_id=1, attempt_id=attempt_id)
        # 核对 before 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 的预期契约
        assert before["settlement_attempts"] == before["attempt_limit"] == 1
        # 核对 attempt_id、row、list_permanent_settlements、sessions 满足 audited_retry_preserves_total_attempts_and_money_the…
        assert attempt_id in {row["attempt_id"] for row in await list_permanent_settlements(sessions, enterprise_id=1)}
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 attempt 场景数据
            attempt = await db.get(ProviderAttempt, attempt_id)
            # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 quota 场景数据
            quota = await db.get(QuotaReservation, attempt.quota_reservation_id)
            # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 responsibility 场…
            responsibility = quota.remaining_reserved_quota_eq
        # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 kwargs 场景数据
        kwargs = dict(
            enterprise_id=1,
            attempt_id=attempt_id,
            expected_version=version,
            actor_user_id=actor_id,
            operator="operator@maintenance-host",
            reason="INC-214 dependency repaired; recheck frozen evidence",
        )
        # 保留 result 的实际执行结果，供 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 核对行为
        result = await retry_permanent_settlement(sessions, **kwargs, at=NOW + timedelta(seconds=3))
        # 核对 result、version 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 的预期契约
        assert result["settlement_status"] == "retry" and result["version"] == version + 1
        # 核对 result 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 的预期契约
        assert result["settlement_attempts"] == 1 and result["attempt_limit"] == 2
        # 核对 result 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 的预期契约
        assert result["last_error"] == "accounting_evidence_invalid"
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 audit 场景数据
            audit = await db.scalar(
                select(AuditOutboxEvent).where(AuditOutboxEvent.event_id == result["audit_event_id"])
            )
            # 核对 audit.payload 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 的…
            assert audit.payload["action"] == "gateway.settlement.retry"
            # 核对 actor_id、audit.payload 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_com…
            assert audit.payload["user_id"] == actor_id and audit.payload["enterprise_id"] == 1
            # 核对 kwargs、audit.payload 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_compl…
            assert audit.payload["detail"]["operator"] == kwargs["operator"]
            # 核对 kwargs、audit.payload 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_compl…
            assert audit.payload["detail"]["reason"] == kwargs["reason"]
            # 核对 audit.payload 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 的…
            assert audit.payload["detail"]["before"]["settlement_attempts"] == 1
            # 核对 Await.remaining_reserved_quota_eq、responsibility、db.get、QuotaRes… 满足 audited_retry_preserves_total_att…
            assert (
                await db.get(QuotaReservation, attempt.quota_reservation_id)
            ).remaining_reserved_quota_eq == responsibility
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion …
        with pytest.raises(GatewayStateError, match="settlement_maintenance_version_conflict"):
            # 等待 retry_permanent_settlement 完成 test_audited_retry_preserves_total_attempts_and_money_then_rejects_repla…
            await retry_permanent_settlement(sessions, **kwargs)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion …
        with pytest.raises(GatewayStateError, match="settlement_maintenance_not_permanent"):
            # 等待 retry_permanent_settlement 完成 test_audited_retry_preserves_total_attempts_and_money_then_rejects_repla…
            await retry_permanent_settlement(sessions, **{**kwargs, "expected_version": version + 1})
        # 核对 GatewaySettlementWorker(…).failed、old_claim、RuntimeError、NOW、Gat… 满足 audited_retry_preserves_total_attempt…
        assert (
            await GatewaySettlementWorker(lifecycle).failed(old_claim, RuntimeError("stale owner"), now=NOW) == "lost"
        )
        # 核对 GatewaySettlementWorker(…).run_once、GatewaySettlementWorker、life… 满足 audited_retry_preserves_total_attempt…
        assert (await GatewaySettlementWorker(lifecycle).run_once(now=NOW + timedelta(seconds=4)))["succeeded"] == 1
        # 为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 准备 completed 场景数据
        completed = await inspect_settlement(sessions, enterprise_id=1, attempt_id=attempt_id)
        # 核对 completed 满足 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion 的预期契约
        assert completed["settlement_attempts"] == 2 and completed["settlement_status"] == "completed"
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion …
        with pytest.raises(GatewayStateError, match="settlement_maintenance_not_permanent"):
            # 等待 retry_permanent_settlement 完成 test_audited_retry_preserves_total_attempts_and_money_then_rejects_repla…
            await retry_permanent_settlement(sessions, **{**kwargs, "expected_version": completed["version"]})
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_completion …
        with pytest.raises(GatewayStateError, match="settlement_attempt_not_found"):
            # 等待 inspect_settlement 完成 test_audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_co…
            await inspect_settlement(sessions, enterprise_id=999999, attempt_id=attempt_id)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).select_from(…).where、UsageRecord.request_id、… 满足 audited_retry_preserves_total_att…
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(UsageRecord)
                    .where(UsageRecord.request_id == old_claim.request.request_id)
                )
                == 1
            )
            # 核对 db.scalar、select(…).select_from(…).where、AuditOutboxEvent.event_… 满足 audited_retry_preserves_total_att…
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(AuditOutboxEvent)
                    .where(AuditOutboxEvent.event_id == result["audit_event_id"])
                )
                == 1
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_audited_retry_preserves_total_attempts_and_money_then_rejects_replay_and_comp…
        await engine.dispose()


# 验证 failed_audit_commit_cannot_requeue_permanent_work 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_failed_audit_commit_cannot_requeue_permanent_work(settlement_schema, monkeypatch):
    # 为 failed_audit_commit_cannot_requeue_permanent_work 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 failed_audit_commit_cannot_requeue_permanent_work 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 failed_audit_commit_cannot_requeue_permanent_work 准备 (_, _, attempt_id, version, actor_id) 场景数据
        _, _, attempt_id, version, actor_id = await _case(sessions)
        # 为 failed_audit_commit_cannot_requeue_permanent_work 准备 real_log 场景数据
        real_log = AuditService.log
        # 为 failed_audit_commit_cannot_requeue_permanent_work 准备 events 场景数据
        events = []

        # 定义异步函数 fail_after_audit_insert，封装此处处理步骤
        async def fail_after_audit_insert(*args, **kwargs):
            # 通过 events.append 维护 fail_after_audit_insert 的阶段集合，使后续成员处理基于最新状态
            events.append(await real_log(*args, **kwargs))
            # 终止 fail_after_audit_insert 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("audit transaction interrupted")

        # 为 failed_audit_commit_cannot_requeue_permanent_work 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(AuditService, "log", fail_after_audit_insert)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 failed_audit_commit_cannot_requeue_permanent_work 通过
        with pytest.raises(RuntimeError, match="audit transaction interrupted"):
            # 等待 retry_permanent_settlement 完成 test_failed_audit_commit_cannot_requeue_permanent_work 此阶段的边界操作
            await retry_permanent_settlement(
                sessions,
                enterprise_id=1,
                attempt_id=attempt_id,
                expected_version=version,
                actor_user_id=actor_id,
                operator="operator@host",
                reason="retry after repair",
            )
        # 为 failed_audit_commit_cannot_requeue_permanent_work 准备 stored 场景数据
        stored = await inspect_settlement(sessions, enterprise_id=1, attempt_id=attempt_id)
        # 核对 version、stored 满足 failed_audit_commit_cannot_requeue_permanent_work 的预期契约
        assert stored["version"] == version and stored["settlement_status"] == "permanent"
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、select(…).select_from(…).where、AuditOutboxEvent.event_… 满足 failed_audit_commit_cannot_requeu…
            assert (
                await db.scalar(
                    select(func.count()).select_from(AuditOutboxEvent).where(AuditOutboxEvent.event_id.in_(events))
                )
                == 0
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_failed_audit_commit_cannot_requeue_permanent_work 结束后继续占用该资源
        await engine.dispose()


# 验证 manual_retry_requires_active_platform_admin 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(("role", "active"), [("enterprise_owner", True), ("admin", False)])
async def test_manual_retry_requires_active_platform_admin(settlement_schema, monkeypatch, role, active):
    # 为 manual_retry_requires_active_platform_admin 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 manual_retry_requires_active_platform_admin 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 manual_retry_requires_active_platform_admin 准备 (_, _, attempt_id, version, actor_id) 场景数据
        _, _, attempt_id, version, actor_id = await _case(sessions, role=role, active=active)
        # 为 manual_retry_requires_active_platform_admin 准备 audit 场景数据
        audit = AsyncMock()
        # 为 manual_retry_requires_active_platform_admin 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(AuditService, "log", audit)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 manual_retry_requires_active_platform_admin 通过
        with pytest.raises(GatewayStateError, match="settlement_maintenance_admin_required"):
            # 等待 retry_permanent_settlement 完成 test_manual_retry_requires_active_platform_admin 此阶段的边界操作
            await retry_permanent_settlement(
                sessions,
                enterprise_id=1,
                attempt_id=attempt_id,
                expected_version=version,
                actor_user_id=actor_id,
                operator="operator@host",
                reason="dependency repaired",
            )
        # 核对 manual_retry_requires_active_platform_admin 的调用或失败契约，防止仅返回成功而漏验副作用
        audit.assert_not_awaited()
        # 核对 version、inspect_settlement、sessions、attempt_id 满足 manual_retry_requires_active_platform_admin 的预期契约
        assert (await inspect_settlement(sessions, enterprise_id=1, attempt_id=attempt_id))["version"] == version
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_manual_retry_requires_active_platform_admin 结束后继续占用该资源
        await engine.dispose()
