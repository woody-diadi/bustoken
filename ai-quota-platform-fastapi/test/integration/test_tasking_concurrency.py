"""Real MySQL ownership tests; external HTTP and SMTP side effects are stubbed."""

# 模块说明：实现 test_tasking_concurrency 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 os 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
import os

# 装配 sys 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
import sys

# 装配 SimpleNamespace 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid4 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
import pytest

# 装配 pytest_asyncio 依赖，使 test_tasking_concurrency 使用标准接口完成其职责
import pytest_asyncio

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, text, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import claims

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import status as background_status

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用真实实现 app.background.results，避免在本模块复制其规则
from app.background.results import collect_pass_counts

# 复用真实实现 app.background.runtime，避免在本模块复制其规则
from app.background.runtime import Poller

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import database

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings, settings

# 复用真实实现 app.domains.alerting，避免在本模块复制其规则
from app.domains.alerting import runtime as alerts

# 复用真实实现 app.domains.alerting.models，避免在本模块复制其规则
from app.domains.alerting.models import EnterpriseAlertDelivery, EnterpriseAlertEvent, EnterpriseAlertPolicy

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import NotificationChannel

# 复用真实实现 app.domains.credentials.models，避免在本模块复制其规则
from app.domains.credentials.models import Credential

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.background_task，避免在本模块复制其规则
from app.domains.platform.models.background_task import BackgroundTaskRun

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import audit_service

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import local_inference_service as local_service

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import local_inference_worker as local_worker

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import (
    AccountQuotaPollState,
    LocalInferenceModelSync,
    Provider,
    ProviderAccount,
    ProviderQuotaSource,
)

# 复用真实实现 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel

# 复用真实实现 app.domains.supply.quota_runtime，避免在本模块复制其规则
from app.domains.supply.quota_runtime import worker as quota_worker

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaErrorCategory,
    QuotaFailure,
    QuotaObservationResult,
    QuotaObservationStatus,
)

# 复用真实实现 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _clone, _engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则
from tools.validate_mysql_release import (
    _require_safe_schema,
)


# 业务意图：为测试场景构造 方法 _now 所需的输入、状态或替身。
def _now():
    """为测试场景构造 方法 _now 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return datetime.now(UTC).replace(tzinfo=None)


# 业务意图：Install and clean an independently owned temporary release schema.
@pytest.fixture(scope="module")
def tasking_schema():
    """Install and clean an independently owned temporary release schema."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_acceptance_schema() as schema:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema


# 业务意图：为测试场景构造 方法 sessions 所需的输入、状态或替身。
@pytest_asyncio.fixture
async def sessions(tasking_schema, monkeypatch):
    """为测试场景构造 方法 sessions 所需的输入、状态或替身。"""
    # 调用 _engine 获取 engine，供后续业务分支继续处理。
    engine = _engine(tasking_schema)
    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 遍历 (database, claims, background_status, quota_worker, local_worker, alert…，逐项执行当前集合的处理逻辑。
    for module in (database, claims, background_status, quota_worker, local_worker, alerts):
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(module, "async_session", factory)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield factory
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 业务意图：为测试场景构造 方法 _account 所需的输入、状态或替身。
async def _account(sessions, *, local=False, quota=False):
    """为测试场景构造 方法 _account 所需的输入、状态或替身。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 _clone 获取 provider，供后续业务分支继续处理。
        provider = _clone(await db.get(Provider, 1001), code=uuid4().hex, status="active")
        # 根据 local 选择对应业务分支。
        if local:
            # 准备 provider.provider_type，作为当前流程的中间状态或输出数据。
            provider.provider_type = "ollama"
            # 准备 provider.probe_enabled，作为当前流程的中间状态或输出数据。
            provider.probe_enabled = True
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(provider)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 ProviderAccount 获取 account，供后续业务分支继续处理。
        account = ProviderAccount(
            enterprise_id=1,
            scope="enterprise",
            scope_key="enterprise:1",
            provider_id=provider.id,
            provider_scope_key=provider.scope_key,
            account_label=uuid4().hex,
            availability_mode="quota_windows",
            auth_scheme="none",
            manual_status="enabled",
            unknown_usage_policy_version="test-v1",
        )
        # 根据 quota 选择对应业务分支。
        if quota:
            # 调用 ProviderQuotaSource 获取 source，供后续业务分支继续处理。
            source = ProviderQuotaSource(
                enterprise_id=1,
                scope="enterprise",
                scope_key="enterprise:1",
                provider_id=provider.id,
                provider_scope_key=provider.scope_key,
                name=uuid4().hex,
                resource_mode="quota_windows",
                acquisition_mode="active_http",
                auth_scheme="none",
                request_config={"url": "https://example.com/quota", "method": "GET"},
                response_mapping={},
                host_allowlist={"hosts": ["example.com"]},
                enabled=True,
                verified_at=_now(),
                verification_status="verified",
                timeout_ms=30000,
                poll_interval_seconds=60,
                freshness_grace_seconds=60,
                jitter_ratio=0,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(source)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 准备 account.quota_source_id，作为当前流程的中间状态或输出数据。
            account.quota_source_id = source.id
            # 准备 account.quota_source_scope_key，作为当前流程的中间状态或输出数据。
            account.quota_source_scope_key = source.scope_key
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(account)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 根据 quota 选择对应业务分支。
        if quota:
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(
                AccountQuotaPollState(
                    enterprise_id=1,
                    scope="enterprise",
                    scope_key="enterprise:1",
                    account_id=account.id,
                    next_poll_at=_now() - timedelta(minutes=1),
                )
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return account.id


# 业务意图：验证 方法 test_replicas_share_completion_slots_and_failed_work_can_retry 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_replicas_share_completion_slots_and_failed_work_can_retry(sessions):
    """验证 方法 test_replicas_share_completion_slots_and_failed_work_can_retry 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (entered, finish)，作为当前流程的中间状态或输出数据。
    entered, finish = asyncio.Event(), asyncio.Event()
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = []

    # 业务意图：为测试场景构造 方法 runner 所需的输入、状态或替身。
    async def runner():
        """为测试场景构造 方法 runner 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(1)
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await finish.wait()

    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job(uuid4().hex, 86400, runner)
    # 准备 (first, second)，作为当前流程的中间状态或输出数据。
    first, second = Poller((job,)), Poller((job,))
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(first.run_once(job))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(entered.wait(), 3)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await second.run_once(job) > 0
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set 完成当前阶段的外部交互或状态处理。
        finish.set()
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await second.run_once(job) > 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert calls == [1]

    # 调用 Job 获取 failed，供后续业务分支继续处理。
    failed = Job(uuid4().hex, 86400, AsyncMock(side_effect=ConnectionError("retryable")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ConnectionError):
        # 调用 run_once 完成当前阶段的外部交互或状态处理。
        await first.run_once(failed)
    # 调用 AsyncMock 获取 runner，供后续业务分支继续处理。
    runner = AsyncMock()
    # 调用 Job 获取 retry，供后续业务分支继续处理。
    retry = Job(failed.name, failed.interval_seconds, runner)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await second.run_once(retry) > 0
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    runner.assert_not_awaited()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(BackgroundTaskRun, f"poller:{failed.name}")
        # 准备 row.result，作为当前流程的中间状态或输出数据。
        row.result = {**row.result, "retry_at": claims.utc_text(_now() - timedelta(seconds=1))}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await second.run_once(retry) == 0
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    runner.assert_awaited_once()


# 业务意图：验证 方法 test_expired_job_is_reclaimed_and_old_owner_cannot_renew_finish_or_release 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_expired_job_is_reclaimed_and_old_owner_cannot_renew_finish_or_release(sessions):
    """验证 方法 test_expired_job_is_reclaimed_and_old_owner_cannot_renew_finish_or_release 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = uuid4().hex

    # 业务意图：为测试场景构造 方法 claim 所需的输入、状态或替身。
    async def claim():
        """为测试场景构造 方法 claim 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await claims.claim_job(name, 86400, lease_seconds=10, retry_seconds=1)

    # 调用 claim 获取 (old, _)，供后续业务分支继续处理。
    old, _ = await claim()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert old is not None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(
            update(BackgroundTaskRun)
            .where(BackgroundTaskRun.idempotency_key == old.key)
            .values(claim_expires_at=_now() - timedelta(seconds=1))
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await claims.renew_job(old, 10)
    # 调用 claim 获取 (new, _)，供后续业务分支继续处理。
    new, _ = await claim()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert new is not None and old.token != new.token
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LeaseLostError):
        # 调用 complete_job 完成当前阶段的外部交互或状态处理。
        await claims.complete_job(old)
    # 调用 release_job 完成当前阶段的外部交互或状态处理。
    await claims.release_job(old)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await claims.renew_job(new, 10)
    # 调用 complete_job 完成当前阶段的外部交互或状态处理。
    await claims.complete_job(new)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await claim())[0] is None


# 业务意图：验证 方法 test_audit_outbox_uses_utc_and_direct_processing_is_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_audit_outbox_uses_utc_and_direct_processing_is_idempotent(sessions):
    """验证 方法 test_audit_outbox_uses_utc_and_direct_processing_is_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(text("SET time_zone = '+08:00'"))
        # 调用 log 获取 identity，供后续业务分支继续处理。
        identity = await audit_service.AuditService.log(db, action="test.utc", is_privileged=False)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 调用 gather 完成当前阶段的外部交互或状态处理。
    await asyncio.gather(*(audit_service.run_audit_outbox_pass() for _ in range(2)))
    # 调用 gather 获取 values，供后续业务分支继续处理。
    values = await asyncio.gather(*(audit_service.write_audit_outbox_event(identity) for _ in range(2)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values[0] == values[1] and values[0] is not None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 scalar 获取 event，供后续业务分支继续处理。
        event = await db.scalar(select(AuditOutboxEvent).where(AuditOutboxEvent.event_id == identity))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.published_at >= event.created_at == event.available_at
        # 保证内部不变量成立，避免无效状态继续传播。
        assert event.processed_at is not None and event.publish_attempts == 1


# 业务意图：验证 方法 test_audit_pass_rolls_back_partial_writes_and_retries_legacy_published_events 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_audit_pass_rolls_back_partial_writes_and_retries_legacy_published_events(sessions, monkeypatch):
    """验证 方法 test_audit_pass_rolls_back_partial_writes_and_retries_legacy_published_events 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 log 获取 bad_id，供后续业务分支继续处理。
        bad_id = await audit_service.AuditService.log(db, action="test.bad", is_privileged=False)
        # 调用 log 获取 good_id，供后续业务分支继续处理。
        good_id = await audit_service.AuditService.log(db, action="test.good", is_privileged=False)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
    # 准备 original，作为当前流程的中间状态或输出数据。
    original = audit_service._write_single_audit

    # 业务意图：为测试场景构造 方法 fail_after_write 所需的输入、状态或替身。
    async def fail_after_write(db, payload):
        """为测试场景构造 方法 fail_after_write 所需的输入、状态或替身。"""
        # 调用 original 获取 result，供后续业务分支继续处理。
        result = await original(db, payload)
        # 根据 payload['action'] == 'test.bad' 选择对应业务分支。
        if payload["action"] == "test.bad":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("force rollback after audit and chain were written")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return result

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_write_single_audit", fail_after_write)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 调用 run_audit_outbox_pass 完成当前阶段的外部交互或状态处理。
        await audit_service.run_audit_outbox_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (counts.claimed, counts.succeeded, counts.failed) == (2, 1, 1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 scalar 获取 bad，供后续业务分支继续处理。
        bad = await db.scalar(select(AuditOutboxEvent).where(AuditOutboxEvent.event_id == bad_id))
        # 调用 scalar 获取 good，供后续业务分支继续处理。
        good = await db.scalar(select(AuditOutboxEvent).where(AuditOutboxEvent.event_id == good_id))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert bad.processed_at is None and bad.last_error_code == "ValueError"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert good.processed_at is not None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (
            await db.scalar(
                select(func.count())
                .select_from(audit_service.AuditLog)
                .where(audit_service.AuditLog.action == "test.bad")
            )
            == 0
        )
        # A pre-migration publication must not hide an unprocessed intent forever.
        bad.published_at = _now()
        # 准备 bad.available_at，作为当前流程的中间状态或输出数据。
        bad.available_at = _now() - timedelta(seconds=1)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_write_single_audit", original)
    # 调用 run_audit_outbox_pass 完成当前阶段的外部交互或状态处理。
    await audit_service.run_audit_outbox_pass()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (
            await db.scalar(
                select(func.count())
                .select_from(audit_service.AuditLog)
                .where(audit_service.AuditLog.action == "test.bad")
            )
            == 1
        )
        # 调用 verify_chain_integrity 获取 integrity，供后续业务分支继续处理。
        integrity = await audit_service.AuditService.verify_chain_integrity(db)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert integrity["valid"]


# 业务意图：验证 方法 test_probe_stale_result_cannot_clear_replacement_claim 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_probe_stale_result_cannot_clear_replacement_claim(sessions, monkeypatch):
    """验证 方法 test_probe_stale_result_cannot_clear_replacement_claim 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _account 获取 account_id，供后续业务分支继续处理。
    account_id = await _account(sessions, local=True)
    # 准备 (entered, finish)，作为当前流程的中间状态或输出数据。
    entered, finish = asyncio.Event(), asyncio.Event()

    # 业务意图：为测试场景构造 方法 probe 所需的输入、状态或替身。
    async def probe():
        """为测试场景构造 方法 probe 所需的输入、状态或替身。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await finish.wait()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"status": "healthy", "diagnostic_code": "stale", "safe_message": "test", "latency_ms": 1}

    # 调用 SimpleNamespace 获取 adapter，供后续业务分支继续处理。
    adapter = SimpleNamespace(probe=probe)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(local_service, "adapter_for_account", AsyncMock(return_value=(None, adapter)))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await db.execute(
            update(ProviderAccount)
            .where(ProviderAccount.id == account_id)
            .values(
                probe_claim_token="old",
                probe_claim_expires_at=_now() + timedelta(minutes=1),
            )
        )

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute():
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 调用 probe_account 完成当前阶段的外部交互或状态处理。
            await local_service.probe_account(db, await db.get(ProviderAccount, account_id), claim_token="old")

    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(execute())
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(entered.wait(), 3)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as db:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(
                update(ProviderAccount)
                .where(ProviderAccount.id == account_id)
                .values(
                    probe_claim_token="new",
                    probe_claim_expires_at=_now() + timedelta(minutes=1),
                )
            )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set 完成当前阶段的外部交互或状态处理。
        finish.set()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LeaseLostError):
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task
    # 调用 _clear_probe_claim 完成当前阶段的外部交互或状态处理。
    await local_worker._clear_probe_claim(account_id, "old")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(ProviderAccount, account_id)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row.probe_claim_token == "new" and row.last_probe_code != "stale"
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(LeaseLostError):
            # 调用 probe_account 完成当前阶段的外部交互或状态处理。
            await local_service.probe_account(db, row, claim_token="old")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert local_service.adapter_for_account.await_count == 1


# 业务意图：为测试场景构造 方法 _sync_task 所需的输入、状态或替身。
async def _sync_task(sessions, account_id):
    """为测试场景构造 方法 _sync_task 所需的输入、状态或替身。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 scalar 获取 user_id，供后续业务分支继续处理。
        user_id = await db.scalar(select(User.id).where(User.enterprise_id == 1).limit(1))
        # 调用 LocalInferenceModelSync 获取 task，供后续业务分支继续处理。
        task = LocalInferenceModelSync(
            enterprise_id=1,
            scope="enterprise",
            scope_key="enterprise:1",
            target_type="account",
            target_id=account_id,
            requested_by_user_id=user_id,
            idempotency_key=uuid4().hex,
            status="queued",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(task)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return task.id


# 业务意图：验证 方法 test_cancelled_model_sync_is_reclaimed_and_completed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_cancelled_model_sync_is_reclaimed_and_completed(sessions, monkeypatch):
    """验证 方法 test_cancelled_model_sync_is_reclaimed_and_completed 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _account 获取 account_id，供后续业务分支继续处理。
    account_id = await _account(sessions, local=True)
    # 调用 _sync_task 获取 task_id，供后续业务分支继续处理。
    task_id = await _sync_task(sessions, account_id)
    # 调用 Event 获取 entered，供后续业务分支继续处理。
    entered = asyncio.Event()

    # 业务意图：为测试场景构造 方法 discover 所需的输入、状态或替身。
    async def discover():
        """为测试场景构造 方法 discover 所需的输入、状态或替身。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await asyncio.Event().wait()

    # 调用 SimpleNamespace 获取 adapter，供后续业务分支继续处理。
    adapter = SimpleNamespace(discover_models=discover)

    # 业务意图：为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。
    async def adapter_for_account(db, account, **kwargs):
        """为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await db.get(Provider, account.provider_id), adapter

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(local_service, "adapter_for_account", adapter_for_account)
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(local_worker.run_local_inference_model_sync_pass(limit=1))
    # 调用 wait_for 完成当前阶段的外部交互或状态处理。
    await asyncio.wait_for(entered.wait(), 3)
    # 调用 cancel 完成当前阶段的外部交互或状态处理。
    task.cancel()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(asyncio.CancelledError):
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(LocalInferenceModelSync, task_id)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row.status == "running" and row.claim_token
        # 准备 old，作为当前流程的中间状态或输出数据。
        old = row.claim_token
        # 准备 row.claim_expires_at，作为当前流程的中间状态或输出数据。
        row.claim_expires_at = _now() - timedelta(seconds=1)
    # 调用 AsyncMock 获取 adapter.discover_models，供后续业务分支继续处理。
    adapter.discover_models = AsyncMock(return_value=[{"remote_model_id": "test-model", "display_name": "Test"}])
    # 调用 run_local_inference_model_sync_pass 获取 result，供后续业务分支继续处理。
    result = await local_worker.run_local_inference_model_sync_pass(limit=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"claimed": 1, "completed": 1, "failed": 0}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(LocalInferenceModelSync, task_id)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row.status == "completed" and row.claim_token is None and row.discovered_count == 1
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(LeaseLostError):
            # 调用 lock_model_sync_claim 完成当前阶段的外部交互或状态处理。
            await local_service.lock_model_sync_claim(db, task_id, old)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (
            await db.scalar(
                select(func.count())
                .select_from(ProviderAccountModel)
                .where(
                    ProviderAccountModel.provider_account_id == account_id,
                )
            )
            == 1
        )


# 业务意图：验证 方法 test_model_sync_stale_discovery_cannot_write_bindings 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_model_sync_stale_discovery_cannot_write_bindings(sessions, monkeypatch):
    """验证 方法 test_model_sync_stale_discovery_cannot_write_bindings 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _account 获取 account_id，供后续业务分支继续处理。
    account_id = await _account(sessions, local=True)
    # 调用 _sync_task 获取 task_id，供后续业务分支继续处理。
    task_id = await _sync_task(sessions, account_id)
    # 准备 (claimed_id, token)，作为当前流程的中间状态或输出数据。
    claimed_id, token = (await local_worker._claim_model_sync_tasks())[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert claimed_id == task_id

    # 业务意图：为测试场景构造 方法 discover 所需的输入、状态或替身。
    async def discover():
        """为测试场景构造 方法 discover 所需的输入、状态或替身。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as db:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(
                update(LocalInferenceModelSync)
                .where(LocalInferenceModelSync.id == task_id)
                .values(
                    claim_token="replacement",
                    claim_expires_at=_now() + timedelta(minutes=1),
                )
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [{"remote_model_id": "stale-model", "display_name": "Stale"}]

    # 业务意图：为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。
    async def adapter_for_account(db, account, **kwargs):
        """为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await db.get(Provider, account.provider_id), SimpleNamespace(discover_models=discover)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(local_service, "adapter_for_account", adapter_for_account)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(LeaseLostError):
            # 调用 sync_account_models 完成当前阶段的外部交互或状态处理。
            await local_service.sync_account_models(
                db,
                await db.get(ProviderAccount, account_id),
                task_claim=(task_id, token),
            )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (
            await db.scalar(
                select(func.count())
                .select_from(ProviderAccountModel)
                .where(
                    ProviderAccountModel.provider_account_id == account_id,
                )
            )
            == 0
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await local_worker._renew_model_sync_claim(task_id, token)


# 业务意图：为测试场景构造 方法 _delivery 所需的输入、状态或替身。
async def _delivery(sessions):
    """为测试场景构造 方法 _delivery 所需的输入、状态或替身。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 scalar 获取 user，供后续业务分支继续处理。
        user = await db.scalar(select(User).where(User.enterprise_id == 1).limit(1))
        # 准备 user.email，作为当前流程的中间状态或输出数据。
        user.email = "test@example.invalid"
        # 准备 user.is_active，作为当前流程的中间状态或输出数据。
        user.is_active = True
        # 准备 user.deleted_at，作为当前流程的中间状态或输出数据。
        user.deleted_at = None
        # 调用 EnterpriseAlertPolicy 获取 policy，供后续业务分支继续处理。
        policy = EnterpriseAlertPolicy(
            enterprise_id=1,
            policy_code=uuid4().hex,
            scenario_code="test",
            name="Test",
            settings={},
            target_scope={},
            created_by_user_id=user.id,
            updated_by_user_id=user.id,
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(policy)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 EnterpriseAlertEvent 获取 event，供后续业务分支继续处理。
        event = EnterpriseAlertEvent(
            enterprise_id=1,
            policy_id=policy.id,
            scenario_code="test",
            subject_type="enterprise",
            subject_key="enterprise:1",
            fingerprint=uuid4().bytes * 2,
            title="Test",
            message="Test",
            severity="warning",
            first_seen_at=_now(),
            last_seen_at=_now(),
            opened_at=_now(),
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(event)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 EnterpriseAlertDelivery 获取 delivery，供后续业务分支继续处理。
        delivery = EnterpriseAlertDelivery(
            enterprise_id=1,
            alert_event_id=event.id,
            recipient_user_id=user.id,
            delivery_key=uuid4().hex,
            channel_type="email",
            notification_kind="opened",
            next_attempt_at=_now() - timedelta(seconds=1),
            status="pending",
            payload_redacted={"title": "Test"},
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(delivery)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return delivery.id


# 业务意图：验证 方法 test_two_alert_workers_cannot_claim_the_same_delivery 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_two_alert_workers_cannot_claim_the_same_delivery(sessions, monkeypatch):
    """验证 方法 test_two_alert_workers_cannot_claim_the_same_delivery 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _delivery 获取 delivery_id，供后续业务分支继续处理。
    delivery_id = await _delivery(sessions)
    # 调用 Barrier 获取 barrier，供后续业务分支继续处理。
    barrier = asyncio.Barrier(2)

    # 业务意图：封装测试场景使用的类型 ConcurrentRead 状态、数据或协议替身。
    class ConcurrentRead(AsyncSession):
        """封装测试场景使用的类型 ConcurrentRead 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
        async def execute(self, statement, *args, **kwargs):
            """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
            # 调用 execute 获取 result，供后续业务分支继续处理。
            result = await super().execute(statement, *args, **kwargs)
            # 根据 str(statement).startswith('SELECT') and 'enterprise_alert_deliveries' in str(stat… 选择对应业务分支。
            if str(statement).startswith("SELECT") and "enterprise_alert_deliveries" in str(statement):
                # 调用 wait_for 完成当前阶段的外部交互或状态处理。
                await asyncio.wait_for(barrier.wait(), 3)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return result

    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(sessions.kw["bind"], class_=ConcurrentRead, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(alerts, "async_session", factory)
    # 调用 AsyncMock 获取 send，供后续业务分支继续处理。
    send = AsyncMock(return_value="sent")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(alerts, "_deliver_one", send)
    # 调用 gather 获取 counts，供后续业务分支继续处理。
    counts = await asyncio.gather(*(alerts.run_enterprise_alert_delivery_pass() for _ in range(2)))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert sum(item["claimed"] for item in counts) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert send.await_count == 1 and send.call_args.args[0] == delivery_id


# 业务意图：验证 方法 test_alert_sender_holds_claim_and_rejects_old_version 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_alert_sender_holds_claim_and_rejects_old_version(sessions, monkeypatch):
    """验证 方法 test_alert_sender_holds_claim_and_rejects_old_version 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _delivery 获取 delivery_id，供后续业务分支继续处理。
    delivery_id = await _delivery(sessions)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 Credential 获取 credential，供后续业务分支继续处理。
        credential = Credential(
            enterprise_id=1,
            scope="enterprise",
            scope_key="enterprise:1",
            domain="notification",
            label=uuid4().hex,
            status="active",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(credential)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 NotificationChannel 获取 channel，供后续业务分支继续处理。
        channel = NotificationChannel(
            enterprise_id=1,
            credential_id=credential.id,
            channel_code=uuid4().hex,
            name="Test",
            channel_type="smtp",
            public_config={},
            status="active",
        )
        # 调用 add 完成当前阶段的外部交互或状态处理。
        db.add(channel)
        # 调用 flush 完成当前阶段的外部交互或状态处理。
        await db.flush()
        # 调用 get 获取 delivery，供后续业务分支继续处理。
        delivery = await db.get(EnterpriseAlertDelivery, delivery_id)
        # 准备 delivery.notification_channel_id，作为当前流程的中间状态或输出数据。
        delivery.notification_channel_id = channel.id
        # 准备 delivery.status，作为当前流程的中间状态或输出数据。
        delivery.status = "claimed"
        # 准备 delivery.claimed_at，作为当前流程的中间状态或输出数据。
        delivery.claimed_at = _now() - timedelta(minutes=6)
        # 准备 delivery.attempt_count，作为当前流程的中间状态或输出数据。
        delivery.attempt_count = 1
        # 准备 delivery.version，作为当前流程的中间状态或输出数据。
        delivery.version += 1
        # 准备 version，作为当前流程的中间状态或输出数据。
        version = delivery.version
    # 准备 (entered, finish)，作为当前流程的中间状态或输出数据。
    entered, finish = asyncio.Event(), asyncio.Event()

    # 业务意图：为测试场景构造 方法 smtp 所需的输入、状态或替身。
    async def smtp(*args):
        """为测试场景构造 方法 smtp 所需的输入、状态或替身。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await finish.wait()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"delivered": True}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(alerts, "read_configuration_secret", AsyncMock(return_value="test-only"))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(alerts, "deliver_smtp", smtp)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await alerts._deliver_one(delivery_id, version - 1) == "skipped"
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(alerts._deliver_one(delivery_id, version))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(entered.wait(), 3)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await alerts._deliver_one(delivery_id, version) == "skipped"
        # 调用 run_enterprise_alert_delivery_pass 获取 counts，供后续业务分支继续处理。
        counts = await alerts.run_enterprise_alert_delivery_pass()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert counts["claimed"] == 0
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set 完成当前阶段的外部交互或状态处理。
        finish.set()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await task == "sent"


# 业务意图：为测试场景构造 方法 _quota_result 所需的输入、状态或替身。
def _quota_result(account_id):
    """为测试场景构造 方法 _quota_result 所需的输入、状态或替身。"""
    # 调用 now 获取 now，供后续业务分支继续处理。
    now = datetime.now(UTC)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaObservationResult(
        account_id=account_id,
        source_code="test-quota",
        source_version="v1",
        status=QuotaObservationStatus.FAILED,
        resources=(),
        observed_at=now,
        completed_at=now,
        payload_hash=None,
        failure=QuotaFailure(QuotaErrorCategory.TRANSPORT, "test_unavailable", True),
    )


# 业务意图：验证 方法 test_slow_quota_poll_renews_lease_before_another_worker_can_claim 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_slow_quota_poll_renews_lease_before_another_worker_can_claim(sessions, monkeypatch):
    """验证 方法 test_slow_quota_poll_renews_lease_before_another_worker_can_claim 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _account 获取 account_id，供后续业务分支继续处理。
    account_id = await _account(sessions, quota=True)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    lease_seconds = 6
    # 为 slow_quota_poll_renews_lease_before_another_worker_can_claim 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(settings, "ACCOUNT_QUOTA_POLL_LEASE_SECONDS", lease_seconds)
    # 准备 (entered, finish)，作为当前流程的中间状态或输出数据。
    entered, finish, renewed = asyncio.Event(), asyncio.Event(), asyncio.Event()
    # 为 slow_quota_poll_renews_lease_before_another_worker_can_claim 准备 renewal_count 场景数据
    renewal_count = 0
    # 为 slow_quota_poll_renews_lease_before_another_worker_can_claim 准备 original_renew 场景数据
    original_renew = quota_worker._renew_poll_claim

    async def observe_renewal(claim):
        """Signal only after the initial claim and a heartbeat both commit."""
        # 复用并允许修改外层函数的状态 renewal_count
        nonlocal renewal_count
        # 保留 result 的实际执行结果，供 observe_renewal 核对行为
        result = await original_renew(claim)
        # 依据 result 区分处理路径，保证 observe_renewal 只执行适用分支
        if result:
            # 推进 renewal_count 的累计状态，让后续判定包含本轮处理结果
            renewal_count += 1
            # 依据 renewal_count 区分处理路径，保证 observe_renewal 只执行适用分支
            if renewal_count >= 2:
                # 调用 renewed.set 完成 observe_renewal 此阶段的边界操作
                renewed.set()
        # 将 result 交还调用方，作为 observe_renewal 的处理结果
        return result

    # Observe real successful database renewals before asking another worker to claim.
    monkeypatch.setattr(quota_worker, "_renew_poll_claim", observe_renewal)

    # 业务意图：为测试场景构造 方法 fetch 所需的输入、状态或替身。
    async def fetch(request):
        """为测试场景构造 方法 fetch 所需的输入、状态或替身。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await finish.wait()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _quota_result(request.target.account_id)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota_worker, "_transport", lambda: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota_worker, "_source_validator", lambda _: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # 公共查询运行时已直接构建 ActiveHttpQuotaSource；只替换网络边界，保留领取及续租实现。
    monkeypatch.setattr(quota_worker, "ActiveHttpQuotaSource", lambda *args: SimpleNamespace(fetch=fetch))
    # 调用 next 获取 claim，供后续业务分支继续处理。
    claim = next(item for item in await quota_worker._claim_due_poll_states() if item.account_id == account_id)
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(
        quota_worker.fetch_account_quota(
            account_id=account_id,
            enterprise_id=1,
            reason="scheduled",
            lease_owner=claim.lease_owner,
        )
    )
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 等待 asyncio.wait_for 完成 test_slow_quota_poll_renews_lease_before_another_worker_can_claim 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 10)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 slow_quota_poll_renews_lease_before_another_worker_can_claim 准备 initial_expiry 场景数据
            initial_expiry = await db.scalar(
                select(AccountQuotaPollState.lease_expires_at).where(
                    AccountQuotaPollState.account_id == claim.account_id,
                    AccountQuotaPollState.scope_key == claim.scope_key,
                    AccountQuotaPollState.lease_owner == claim.lease_owner,
                )
            )
        # 核对 initial_expiry 满足 slow_quota_poll_renews_lease_before_another_worker_can_claim 的预期契约
        assert initial_expiry is not None
        # 等待 asyncio.wait_for 完成 test_slow_quota_poll_renews_lease_before_another_worker_can_claim 此阶段的边界操作
        await asyncio.wait_for(renewed.wait(), timeout=lease_seconds)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 slow_quota_poll_renews_lease_before_another_worker_can_claim 准备 renewed_expiry 场景数据
            renewed_expiry = await db.scalar(
                select(AccountQuotaPollState.lease_expires_at).where(
                    AccountQuotaPollState.account_id == claim.account_id,
                    AccountQuotaPollState.scope_key == claim.scope_key,
                    AccountQuotaPollState.lease_owner == claim.lease_owner,
                )
            )
        # A successful heartbeat must extend the persisted lease beyond its previous deadline.
        assert renewed_expiry is not None and renewed_expiry > initial_expiry
        # Pass the first deadline so a missing heartbeat would let another worker reclaim the poll.
        remaining = max(0.0, (initial_expiry - datetime.now(UTC).replace(tzinfo=None)).total_seconds() + 0.25)
        # 等待 asyncio.sleep 完成 test_slow_quota_poll_renews_lease_before_another_worker_can_claim 此阶段的边界操作
        await asyncio.sleep(remaining)
        # 核对 all、item.account_id、account_id、quota_worker._claim_due_poll_stat… 满足 slow_quota_poll_renews_lease_before_a…
        assert all(item.account_id != account_id for item in await quota_worker._claim_due_poll_states())
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set 完成当前阶段的外部交互或状态处理。
        finish.set()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await task).next_poll_at > datetime.now(UTC)


# 业务意图：验证 方法 test_quota_stale_result_is_rejected_before_projection_persistence 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_stale_result_is_rejected_before_projection_persistence(sessions, monkeypatch):
    """验证 方法 test_quota_stale_result_is_rejected_before_projection_persistence 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _account 获取 account_id，供后续业务分支继续处理。
    account_id = await _account(sessions, quota=True)
    # 调用 next 获取 claim，供后续业务分支继续处理。
    claim = next(item for item in await quota_worker._claim_due_poll_states() if item.account_id == account_id)

    # 业务意图：为测试场景构造 方法 fetch 所需的输入、状态或替身。
    async def fetch(request):
        """为测试场景构造 方法 fetch 所需的输入、状态或替身。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as db:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await db.execute(
                update(AccountQuotaPollState)
                .where(AccountQuotaPollState.account_id == account_id)
                .values(
                    lease_owner="replacement",
                    lease_expires_at=_now() + timedelta(minutes=1),
                )
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _quota_result(account_id)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota_worker, "_transport", lambda: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota_worker, "_source_validator", lambda _: None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    # 使用现行 HTTP 查询源构造入口，旧 quota_runtime 工厂已从生产模块删除。
    monkeypatch.setattr(quota_worker, "ActiveHttpQuotaSource", lambda *args: SimpleNamespace(fetch=fetch))
    # 调用 AsyncMock 获取 persist，供后续业务分支继续处理。
    persist = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(quota_worker.AccountQuotaProjectionService, "persist", persist)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LeaseLostError):
        # 调用 fetch_account_quota 完成当前阶段的外部交互或状态处理。
        await quota_worker.fetch_account_quota(
            account_id=account_id,
            enterprise_id=1,
            reason="scheduled",
            lease_owner=claim.lease_owner,
        )
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    persist.assert_not_awaited()
    # 调用 _release_failed_claim 完成当前阶段的外部交互或状态处理。
    await quota_worker._release_failed_claim(claim, "stale")
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await db.scalar(select(AccountQuotaPollState).where(AccountQuotaPollState.account_id == account_id))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row.lease_owner == "replacement" and row.last_error_code != "stale"


# 业务意图：验证 方法 test_slow_job_keeps_ownership_across_multiple_schedule_slots 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_slow_job_keeps_ownership_across_multiple_schedule_slots(sessions):
    """验证 方法 test_slow_job_keeps_ownership_across_multiple_schedule_slots 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (entered, finish)，作为当前流程的中间状态或输出数据。
    entered, finish = asyncio.Event(), asyncio.Event()
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = []
    # 调用 Settings 获取 config，供后续业务分支继续处理。
    config = Settings(DEBUG=True, POLLER_LEASE_SECONDS=2)

    # 业务意图：为测试场景构造 方法 run 所需的输入、状态或替身。
    async def run():
        """为测试场景构造 方法 run 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(1)
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await finish.wait()

    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job(uuid4().hex, 1, run)
    # 准备 (first, second)，作为当前流程的中间状态或输出数据。
    first, second = Poller((job,), config=config), Poller((job,), config=config)
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(first.run_once(job))
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(entered.wait(), 3)
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(2.5)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await second.run_once(job) > 0
        # 保证内部不变量成立，避免无效状态继续传播。
        assert calls == [1]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set 完成当前阶段的外部交互或状态处理。
        finish.set()
        # 调用 task 完成当前阶段的外部交互或状态处理。
        await task
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await second.run_once(job) == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert calls == [1, 1]


# 业务意图：A second pass must not take over active local I/O after the original TTL.
@pytest.mark.asyncio
@pytest.mark.parametrize("job_type", ["probe", "model_sync"])
async def test_slow_local_inference_keeps_its_claim(sessions, monkeypatch, job_type):
    """A second pass must not take over active local I/O after the original TTL."""
    # 调用 _account 获取 account_id，供后续业务分支继续处理。
    account_id = await _account(sessions, local=True)
    # 准备 (entered, finish)，作为当前流程的中间状态或输出数据。
    entered, finish = asyncio.Event(), asyncio.Event()

    # 业务意图：为测试场景构造 方法 wait_for_response 所需的输入、状态或替身。
    async def wait_for_response():
        """为测试场景构造 方法 wait_for_response 所需的输入、状态或替身。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 调用 wait 完成当前阶段的外部交互或状态处理。
        await finish.wait()
        # 根据 job_type == 'probe' 选择对应业务分支。
        if job_type == "probe":
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {"status": "healthy", "diagnostic_code": "test", "safe_message": "Test", "latency_ms": 1}
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return [{"remote_model_id": "renewed-model", "display_name": "Test"}]

    # 调用 SimpleNamespace 获取 adapter，供后续业务分支继续处理。
    adapter = SimpleNamespace(probe=wait_for_response, discover_models=wait_for_response)

    # 业务意图：为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。
    async def adapter_for_account(db, account, **kwargs):
        """为测试场景构造 方法 adapter_for_account 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await db.get(Provider, account.provider_id), adapter

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(local_service, "adapter_for_account", adapter_for_account)
    # 根据 job_type == 'probe' 选择对应业务分支。
    if job_type == "probe":
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(settings, "LOCAL_INFERENCE_PROBE_LEASE_SECONDS", 2)
        # 准备 run，作为当前流程的中间状态或输出数据。
        run = local_worker.run_local_inference_health_pass
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(settings, "LOCAL_INFERENCE_MODEL_SYNC_LEASE_SECONDS", 2)
        # 调用 _sync_task 获取 task_id，供后续业务分支继续处理。
        task_id = await _sync_task(sessions, account_id)

        # 业务意图：为测试场景构造 方法 run 所需的输入、状态或替身。
        async def run():
            """为测试场景构造 方法 run 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return await local_worker.run_local_inference_model_sync_pass(limit=1)

    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(run())
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(entered.wait(), 3)
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(2.5)
        # 根据 job_type == 'probe' 选择对应业务分支。
        if job_type == "probe":
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(identity != account_id for identity, _ in await local_worker._claim_local_probes(set()))
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(identity != task_id for identity, _ in await local_worker._claim_model_sync_tasks())
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 set 完成当前阶段的外部交互或状态处理。
        finish.set()
    # 调用 task 完成当前阶段的外部交互或状态处理。
    await task
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 根据 job_type == 'probe' 选择对应业务分支。
        if job_type == "probe":
            # 调用 get 获取 account，供后续业务分支继续处理。
            account = await db.get(ProviderAccount, account_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert account.last_probe_status == "healthy" and account.probe_claim_token is None
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 get 获取 row，供后续业务分支继续处理。
            row = await db.get(LocalInferenceModelSync, task_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert row.status == "completed" and row.claim_token is None


@pytest.mark.asyncio
async def test_expired_model_sync_lease_is_replaced_once(sessions):
    """Only the new holder may renew an expired model sync lease."""
    account_id = await _account(sessions, local=True)
    task_id = await _sync_task(sessions, account_id)
    first = dict(await local_worker._claim_model_sync_tasks(limit=100))[task_id]
    async with sessions.begin() as db:
        row = await db.get(LocalInferenceModelSync, task_id)
        assert row.status == "running" and row.claim_token == first
        row.claim_expires_at = _now() - timedelta(seconds=1)
    replacement = dict(await local_worker._claim_model_sync_tasks(limit=100))[task_id]
    assert replacement != first
    assert not await local_worker._renew_model_sync_claim(task_id, first)
    assert await local_worker._renew_model_sync_claim(task_id, replacement)
    assert task_id not in dict(await local_worker._claim_model_sync_tasks(limit=100))


# 业务意图：验证 方法 test_interval_changes_do_not_misinterpret_old_completion_slots 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_interval_changes_do_not_misinterpret_old_completion_slots(sessions, monkeypatch):
    """验证 方法 test_interval_changes_do_not_misinterpret_old_completion_slots 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _now 获取 current_time，供后续业务分支继续处理。
    current_time = _now()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "_database_now", AsyncMock(return_value=current_time))
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = uuid4().hex
    # 调用 claim_job 获取 (old, _)，供后续业务分支继续处理。
    old, _ = await claims.claim_job(name, 2, lease_seconds=60, retry_seconds=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert old is not None
    # 调用 complete_job 完成当前阶段的外部交互或状态处理。
    await claims.complete_job(old)
    # 调用 claim_job 获取 (new, delay)，供后续业务分支继续处理。
    new, delay = await claims.claim_job(name, 86400, lease_seconds=60, retry_seconds=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert new is None and 0 < delay <= 86400


# 业务意图：Kill only a task-owned test process; all its database writes target the disposable schema.
@pytest.mark.asyncio
async def test_actual_poller_processes_exclude_duplicates_and_recover_after_kill(tasking_schema, sessions):
    """Kill only a task-owned test process; all its database writes target the disposable schema."""
    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(tasking_schema)
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = uuid4().hex
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = """
import asyncio
import sys
from app.poller import prepare_process
prepare_process()
from app.background.registry import Job
from app.background.runtime import Poller
from app.core.config import Settings
from app.core.database import engine
async def runner():
    print('entered', flush=True)
    if sys.argv[2] == 'wait':
        await asyncio.Event().wait()
async def main():
    try:
        job = Job(sys.argv[1], 86400, runner)
        delay = await Poller((job,), config=Settings(DEBUG=True, POLLER_LEASE_SECONDS=2)).run_once(job)
        print('skipped' if delay > 0 else 'completed', flush=True)
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        await engine.dispose()
asyncio.run(main())
"""
    # 准备 env，作为当前流程的中间状态或输出数据。
    env = {**os.environ, "MYSQL_DB": tasking_schema, "PYTHONDONTWRITEBYTECODE": "1", "SQL_ECHO": "false"}
    # 准备 processes，作为当前流程的中间状态或输出数据。
    processes = []

    # 业务意图：为测试场景构造 方法 launch 所需的输入、状态或替身。
    async def launch(mode):
        """为测试场景构造 方法 launch 所需的输入、状态或替身。"""
        # 调用 create_subprocess_exec 获取 process，供后续业务分支继续处理。
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-B",
            "-c",
            source,
            name,
            mode,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        # 调用 append 完成当前阶段的外部交互或状态处理。
        processes.append(process)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return process

    # 业务意图：为测试场景构造 方法 result 所需的输入、状态或替身。
    async def result(mode):
        """为测试场景构造 方法 result 所需的输入、状态或替身。"""
        # 调用 launch 获取 process，供后续业务分支继续处理。
        process = await launch(mode)
        # 调用 wait_for 获取 (stdout, stderr)，供后续业务分支继续处理。
        stdout, stderr = await asyncio.wait_for(process.communicate(), 20)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert process.returncode == 0, stderr.decode(errors="replace")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return stdout.decode().splitlines()

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 launch 获取 first，供后续业务分支继续处理。
        first = await launch("wait")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await asyncio.wait_for(first.stdout.readline(), 20)).strip() == b"entered"
        # First process renews its own lease while this separate interpreter starts.
        assert await result("finish") == ["skipped"]
        # 调用 kill 完成当前阶段的外部交互或状态处理。
        first.kill()
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(first.wait(), 5)
        # 调用 sleep 完成当前阶段的外部交互或状态处理。
        await asyncio.sleep(2.2)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await result("finish") == ["entered", "completed"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await result("finish") == ["skipped"]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 遍历 processes，逐项执行当前集合的处理逻辑。
        for process in processes:
            # 根据 process.returncode is None 选择对应业务分支。
            if process.returncode is None:
                # 调用 kill 完成当前阶段的外部交互或状态处理。
                process.kill()
            # 调用 wait_for 完成当前阶段的外部交互或状态处理。
            await asyncio.wait_for(process.communicate(), 5)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(BackgroundTaskRun, f"poller:{name}")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row.status == "succeeded" and row.claim_token is None


# 业务意图：Exercise API lifespans against the disposable database with broker imports blocked.
@pytest.mark.asyncio
async def test_four_fresh_api_processes_do_not_start_business_loops(tasking_schema: str) -> None:
    """Exercise API lifespans against the disposable database with broker imports blocked."""
    # 调用 _require_safe_schema 完成当前阶段的外部交互或状态处理。
    _require_safe_schema(tasking_schema)
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = """
import asyncio
import importlib.abc
import os
import sys
class NoBroker(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'dramatiq', 'pika'}:
            raise ImportError('broker packages are intentionally unavailable')
sys.meta_path.insert(0, NoBroker())
importlib.import_module('app.' + os.environ['BUSTOKEN_PROCESS_ROLE'])
from app import main
from app.domains import background_runtime, reservation_worker
from app.domains.archival import runtime as archival
from app.domains.governance import reset_runtime
from app.domains.supply import local_inference_worker
from app.domains.supply.quota_runtime import worker as quota_worker
from app.utils import jwt_utils, redis_client
from app.core.database import engine
from app.core.config import settings
async def unexpected():
    raise AssertionError('API started a business loop')
background_runtime.background_pipeline_loop = unexpected
reservation_worker.reservation_expiry_loop = unexpected
archival.archive_lifecycle_loop = unexpected
reset_runtime.quota_reset_loop = unexpected
local_inference_worker.local_inference_health_loop = unexpected
quota_worker.account_quota_poll_loop = unexpected
jwt_utils.start_token_cleanup = unexpected
async def no_redis():
    return None
redis_client.get_redis = no_redis
main.settings.validate_production_config = lambda: None
main.configure_scheduled_task_logging = lambda **kwargs: None
async def check():
    # API 总预算已分配给主池、审计池和授权池；启动验收核对主池的实际份额。
    role = os.environ['BUSTOKEN_PROCESS_ROLE']
    budget = settings.database_pool_budget(role, separate_audit=role == 'gateway', separate_licensing=True)
    assert engine.pool.size() == budget.main_size
    # 使用实际应用状态验证每个进程独立完成启动，而不是空对象替身。
    async with main.lifespan(main.app):
        assert main.app.state.readiness.phase == "ready"
        assert not any(task.get_name().startswith('poller:') for task in asyncio.all_tasks())
        assert 'app.background.runtime' not in sys.modules
    # 退出生命周期后撤销就绪；业务任务仍由独立 Poller 承担。
    assert main.app.state.readiness.phase == 'stopping'
    print('API isolated', flush=True)
asyncio.run(check())
"""
    # 准备 env，作为当前流程的中间状态或输出数据。
    env = {**os.environ, "MYSQL_DB": tasking_schema, "PYTHONDONTWRITEBYTECODE": "1"}
    # 准备 processes，作为当前流程的中间状态或输出数据。
    processes = []
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 遍历 range(4)，逐项执行当前集合的处理逻辑。
        for role in ("management", "gateway", "audit", "gateway"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            processes.append(
                await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-B",
                    "-c",
                    source,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env={**env, "BUSTOKEN_PROCESS_ROLE": role},
                )
            )
        # 调用 wait_for 获取 outputs，供后续业务分支继续处理。
        outputs = await asyncio.wait_for(asyncio.gather(*(p.communicate() for p in processes)), 30)
        # 遍历 zip(processes, outputs)，逐项执行当前集合的处理逻辑。
        for process, (stdout, stderr) in zip(processes, outputs, strict=True):
            # 保证内部不变量成立，避免无效状态继续传播。
            assert process.returncode == 0, stderr.decode(errors="replace")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert b"API isolated" in stdout
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 遍历 processes，逐项执行当前集合的处理逻辑。
        for process in processes:
            # 根据 process.returncode is None 选择对应业务分支。
            if process.returncode is None:
                # 调用 kill 完成当前阶段的外部交互或状态处理。
                process.kill()
            # 调用 wait_for 完成当前阶段的外部交互或状态处理。
            await asyncio.wait_for(process.communicate(), 5)
