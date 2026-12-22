"""Persisted business outcomes and read-only status against an isolated MySQL schema."""

# 模块说明：实现 test_poller_status_mysql 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime, timedelta, timezone 依赖，使 test_poller_status_mysql 使用标准接口完成其职责
from datetime import datetime, timedelta, timezone

# 装配 AsyncMock 依赖，使 test_poller_status_mysql 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 uuid4 依赖，使 test_poller_status_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_poller_status_mysql 使用标准接口完成其职责
import pytest

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import claims, status

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用真实实现 app.background.results，避免在本模块复制其规则
from app.background.results import PassCounts, collect_pass_counts

# 复用真实实现 app.domains.platform.models.background_task，避免在本模块复制其规则
from app.domains.platform.models.background_task import BackgroundTaskRun

# 复用真实实现 app.domains.supply，避免在本模块复制其规则
from app.domains.supply import local_inference_worker as local_worker

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderAccount

# 复用真实实现 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError

# 复用真实实现 test.integration.test_tasking_concurrency，避免在本模块复制其规则
from test.integration.test_tasking_concurrency import _account, _now

# 复用真实实现 test.integration.test_tasking_concurrency，避免在本模块复制其规则
from test.integration.test_tasking_concurrency import sessions as sessions

# 复用真实实现 test.integration.test_tasking_concurrency，避免在本模块复制其规则
from test.integration.test_tasking_concurrency import tasking_schema as tasking_schema


# 业务意图：验证 方法 test_persistent_business_failure_and_recovery_remain_visible_after_restart 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_persistent_business_failure_and_recovery_remain_visible_after_restart(sessions):
    """验证 方法 test_persistent_business_failure_and_recovery_remain_visible_after_restart 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = uuid4().hex
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job(name, 86400, AsyncMock(), enabled=False)
    # 调用 claim_job 获取 (first, _)，供后续业务分支继续处理。
    first, _ = await claims.claim_job(name, 86400, lease_seconds=60, retry_seconds=1, owner="first-process")
    # 调用 complete_job 完成当前阶段的外部交互或状态处理。
    await claims.complete_job(first, PassCounts(claimed=3, succeeded=1, failed=2, reported=True), duration_ms=123.5)
    # 准备 before，作为当前流程的中间状态或输出数据。
    before = (await status.read_job_status((job,)))["jobs"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before["enabled_here"] is False and before["state"] == "waiting"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before["last_result"]["outcome"] == "partial"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before["last_result"]["counts"]["failed"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before["last_result"]["duration_ms"] == 123.5
    # 保证内部不变量成立，避免无效状态继续传播。
    assert before["last_success_at"] is None and before["consecutive_failures"] == 1
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(BackgroundTaskRun, first.key)
        # 准备 row.result，作为当前流程的中间状态或输出数据。
        row.result = {**row.result, "completed_slot": row.result["completed_slot"] - 1}
    # 调用 claim_job 获取 (second, _)，供后续业务分支继续处理。
    second, _ = await claims.claim_job(name, 86400, lease_seconds=60, retry_seconds=1, owner="restarted-process")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert first.pass_id != second.pass_id
    # 调用 complete_job 完成当前阶段的外部交互或状态处理。
    await claims.complete_job(second, PassCounts(claimed=1, succeeded=1, reported=True))
    # 准备 after，作为当前流程的中间状态或输出数据。
    after = (await status.read_job_status((job,)))["jobs"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after["last_result"]["owner"] == "restarted-process"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after["last_result"]["counts"]["failed"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after["last_success_at"] is not None and after["consecutive_failures"] == 0
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after["last_error_code"] == "BUSINESS_ITEMS_FAILED"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert after["last_error_at"] == before["last_error_at"]


# 业务意图：验证 方法 test_failed_scan_cooldown_is_shared_and_stale_owner_cannot_replace_diagnostics 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_failed_scan_cooldown_is_shared_and_stale_owner_cannot_replace_diagnostics(sessions):
    """验证 方法 test_failed_scan_cooldown_is_shared_and_stale_owner_cannot_replace_diagnostics 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = uuid4().hex
    # 调用 claim_job 获取 (old, _)，供后续业务分支继续处理。
    old, _ = await claims.claim_job(name, 86400, lease_seconds=60, retry_seconds=1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(BackgroundTaskRun, old.key)
        # 准备 row.claim_expires_at，作为当前流程的中间状态或输出数据。
        row.claim_expires_at = _now() - timedelta(seconds=1)
    # 调用 claim_job 获取 (current, _)，供后续业务分支继续处理。
    current, _ = await claims.claim_job(name, 86400, lease_seconds=60, retry_seconds=1, owner="current")
    # 调用 release_job 完成当前阶段的外部交互或状态处理。
    await claims.release_job(old, error_code="StaleError", retry_seconds=30)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LeaseLostError):
        # 调用 complete_job 完成当前阶段的外部交互或状态处理。
        await claims.complete_job(old)
    # 调用 release_job 完成当前阶段的外部交互或状态处理。
    await claims.release_job(current, error_code="ConnectionError", retry_seconds=30)
    # 调用 claim_job 获取 (duplicate, delay)，供后续业务分支继续处理。
    duplicate, delay = await claims.claim_job(name, 86400, lease_seconds=60, retry_seconds=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert duplicate is None and 0 < delay <= 30
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = (await status.read_job_status((Job(name, 86400, AsyncMock()),)))["jobs"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["state"] == "waiting" and item["consecutive_failures"] == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["last_error_code"] == "ConnectionError"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["last_result"]["pass_id"] == current.pass_id


# 业务意图：验证 方法 test_status_distinguishes_never_run_running_expired_and_overdue_without_writes 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_status_distinguishes_never_run_running_expired_and_overdue_without_writes(sessions):
    """验证 方法 test_status_distinguishes_never_run_running_expired_and_overdue_without_writes 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 names，作为当前流程的中间状态或输出数据。
    names = [uuid4().hex for _ in range(4)]
    # 调用 tuple 获取 jobs，供后续业务分支继续处理。
    jobs = tuple(Job(name, 1, AsyncMock()) for name in names)
    # 调用 claim_job 获取 (running, _)，供后续业务分支继续处理。
    running, _ = await claims.claim_job(names[1], 1, lease_seconds=60, retry_seconds=1)
    # 调用 claim_job 获取 (expired, _)，供后续业务分支继续处理。
    expired, _ = await claims.claim_job(names[2], 1, lease_seconds=60, retry_seconds=1)
    # 调用 claim_job 获取 (overdue, _)，供后续业务分支继续处理。
    overdue, _ = await claims.claim_job(names[3], 1, lease_seconds=60, retry_seconds=1)
    # 调用 complete_job 完成当前阶段的外部交互或状态处理。
    await claims.complete_job(overdue)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(BackgroundTaskRun, expired.key)
        # 准备 row.claim_expires_at，作为当前流程的中间状态或输出数据。
        row.claim_expires_at = _now() - timedelta(seconds=1)
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(BackgroundTaskRun, overdue.key)
        # 准备 row.result，作为当前流程的中间状态或输出数据。
        row.result = {"completed_slot": 1, "interval_seconds": 1}
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = (await status.read_job_status(jobs))["jobs"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [item["state"] for item in items] == ["never_run", "running", "lease_expired", "overdue"]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await db.get(BackgroundTaskRun, f"poller:{names[0]}") is None
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await db.get(BackgroundTaskRun, running.key)).claim_token == running.token


# 业务意图：验证 方法 test_pending_scan_without_result_is_due_and_can_be_claimed 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_pending_scan_without_result_is_due_and_can_be_claimed(sessions):
    """验证 方法 test_pending_scan_without_result_is_due_and_can_be_claimed 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = uuid4().hex
    # 调用 claim_job 获取 (old, _)，供后续业务分支继续处理。
    old, _ = await claims.claim_job(name, 60, lease_seconds=60, retry_seconds=1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions.begin() as db:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await db.get(BackgroundTaskRun, old.key)
        # 准备 row.status，作为当前流程的中间状态或输出数据。
        row.status = "pending"
        # 准备 row.claim_token，作为当前流程的中间状态或输出数据。
        row.claim_token = None
        # 准备 row.claim_expires_at，作为当前流程的中间状态或输出数据。
        row.claim_expires_at = None
        # 准备 row.result，作为当前流程的中间状态或输出数据。
        row.result = None
        # 准备 row.updated_at，作为当前流程的中间状态或输出数据。
        row.updated_at = _now() - timedelta(minutes=10)
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = (await status.read_job_status((Job(name, 60, AsyncMock()),)))["jobs"][0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["state"] == "overdue" and item["next_run_at"] is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["last_result"] is None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await db.get(BackgroundTaskRun, old.key)).result is None
    # 调用 claim_job 获取 (current, delay)，供后续业务分支继续处理。
    current, delay = await claims.claim_job(name, 60, lease_seconds=60, retry_seconds=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert current is not None and delay == 0


# 业务意图：验证 方法 test_status_after_interval_change_agrees_with_actual_claim 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "old_interval,new_interval,expected_state,expected_minute", [(3600, 60, "overdue", 1), (60, 3600, "waiting", 60)]
)
async def test_status_after_interval_change_agrees_with_actual_claim(
    sessions, monkeypatch, old_interval, new_interval, expected_state, expected_minute
):
    """验证 方法 test_status_after_interval_change_agrees_with_actual_claim 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = uuid4().hex
    # 调用 datetime 获取 now，供后续业务分支继续处理。
    now = datetime(2026, 9, 6, 12, 10)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "_database_now", AsyncMock(return_value=now))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(status, "_database_now", AsyncMock(return_value=now))
    # 调用 claim_job 获取 (previous, _)，供后续业务分支继续处理。
    previous, _ = await claims.claim_job(name, old_interval, lease_seconds=60, retry_seconds=1)
    # 调用 complete_job 完成当前阶段的外部交互或状态处理。
    await claims.complete_job(previous)
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job(name, new_interval, AsyncMock())
    # 准备 item，作为当前流程的中间状态或输出数据。
    item = (await status.read_job_status((job,)))["jobs"][0]
    # 准备 expected_next，作为当前流程的中间状态或输出数据。
    expected_next = datetime(2026, 9, 6, 12, tzinfo=timezone.utc) + timedelta(minutes=expected_minute)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert datetime.fromisoformat(item["next_run_at"]) == expected_next
    # 保证内部不变量成立，避免无效状态继续传播。
    assert item["state"] == expected_state
    # 调用 claim_job 获取 (current, delay)，供后续业务分支继续处理。
    current, delay = await claims.claim_job(name, new_interval, lease_seconds=60, retry_seconds=1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (current is not None) == (expected_state == "overdue")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert delay == (3000 if expected_state == "waiting" else 0)


# 业务意图：验证 方法 test_health_probe_honors_configured_batch_and_concurrency 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_health_probe_honors_configured_batch_and_concurrency(sessions, monkeypatch):
    """验证 方法 test_health_probe_honors_configured_batch_and_concurrency 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 range(3)，逐项执行当前集合的处理逻辑。
    for _ in range(3):
        # 调用 _account 完成当前阶段的外部交互或状态处理。
        await _account(sessions, local=True)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(local_worker.settings, "LOCAL_INFERENCE_HEALTH_BATCH_SIZE", 2)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(local_worker.settings, "LOCAL_INFERENCE_HEALTH_CONCURRENCY", 1)
    # 准备 (active, peak)，作为当前流程的中间状态或输出数据。
    active, peak = 0, 0

    # 业务意图：为测试场景构造 方法 probe 所需的输入、状态或替身。
    async def probe(account_id, token):
        """为测试场景构造 方法 probe 所需的输入、状态或替身。"""
        # 明确当前作用域对外部状态的读写边界。
        nonlocal active, peak
        # 准备 active，作为当前流程的中间状态或输出数据。
        active += 1
        # 调用 max 获取 peak，供后续业务分支继续处理。
        peak = max(peak, active)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions.begin() as db:
            # 调用 get 获取 row，供后续业务分支继续处理。
            row = await db.get(ProviderAccount, account_id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert row.probe_claim_token == token
            # 调用 _now 获取 row.last_probe_at，供后续业务分支继续处理。
            row.last_probe_at = _now()
            # 准备 row.probe_claim_token，作为当前流程的中间状态或输出数据。
            row.probe_claim_token = None
            # 准备 row.probe_claim_expires_at，作为当前流程的中间状态或输出数据。
            row.probe_claim_expires_at = None
        # 准备 active，作为当前流程的中间状态或输出数据。
        active -= 1
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"status": "healthy"}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(local_worker, "_run_probe_claim", probe)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await local_worker.run_local_inference_health_pass() == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert peak == 1 and counts.claimed == counts.succeeded == 2
