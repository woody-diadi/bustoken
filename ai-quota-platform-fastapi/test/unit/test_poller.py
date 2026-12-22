"""Poller lifecycle and execution contracts without running business side effects."""

# 模块说明：实现 test_poller 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_poller 使用标准接口完成其职责
import asyncio

# 装配 os 依赖，使 test_poller 使用标准接口完成其职责
import os

# 装配 subprocess 依赖，使 test_poller 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_poller 使用标准接口完成其职责
import sys

# 装配 AsyncMock 依赖，使 test_poller 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_poller 使用标准接口完成其职责
import pytest

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import claims

# 复用真实实现 app.background.claims，避免在本模块复制其规则
from app.background.claims import JobClaim

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job, get_jobs

# 复用真实实现 app.background.runtime，避免在本模块复制其规则
from app.background.runtime import Poller

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError


# 业务意图：验证 方法 test_fresh_process_registers_models_and_poller_pool_without_broker_packages 覆盖的业务场景、约束条件和异常边界。
def test_fresh_process_registers_models_and_poller_pool_without_broker_packages() -> None:
    """验证 方法 test_fresh_process_registers_models_and_poller_pool_without_broker_packages 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 source，作为当前流程的中间状态或输出数据。
    source = """
import importlib.abc
import os
import sys
class NoBroker(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'dramatiq', 'pika'}:
            raise ImportError('broker packages are intentionally unavailable')
sys.meta_path.insert(0, NoBroker())
from app.poller import prepare_process
assert 'app.core.database' not in sys.modules
prepare_process()
from app.background.registry import get_jobs
from app.core.config import settings
from app.core.database import engine
from sqlalchemy.orm import configure_mappers
configure_mappers()
assert engine.pool.size() == settings.POLLER_DB_POOL_SIZE
jobs = get_jobs()
assert len(jobs) == 17
assert len({job.name for job in jobs}) == len(jobs)
assert not {'dramatiq', 'pika', 'app.main'} & sys.modules.keys()
print('poller boot passed')
"""
    # 调用 run 获取 result，供后续业务分支继续处理。
    result = subprocess.run(
        [sys.executable, "-B", "-c", source],
        capture_output=True,
        text=True,
        timeout=20,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path), "PYTHONDONTWRITEBYTECODE": "1"},
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.returncode == 0, result.stderr
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "poller boot passed" in result.stdout


# 业务意图：验证 方法 test_registry_uses_real_async_business_passes_and_independent_intervals 覆盖的业务场景、约束条件和异常边界。
def test_registry_uses_real_async_business_passes_and_independent_intervals() -> None:
    """验证 方法 test_registry_uses_real_async_business_passes_and_independent_intervals 覆盖的业务场景、约束条件和异常边界。"""

    # 装配 inspect 依赖，使 test_registry_uses_real_async_business_passes_and_independent_intervals 使用标准接口完成其职责
    import inspect

    # 调用 Settings 获取 config，供后续业务分支继续处理。
    config = Settings(DEBUG=True, ACCOUNT_QUOTA_POLL_SCAN_SECONDS=17, ARCHIVE_INTERVAL_SECONDS=101)
    # 准备 jobs，作为当前流程的中间状态或输出数据。
    jobs = {job.name: job for job in get_jobs(config)}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(jobs) == 17 and all(inspect.iscoroutinefunction(job.runner) for job in jobs.values())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert jobs["account-quota-poll"].interval_seconds == 17
    # 保证内部不变量成立，避免无效状态继续传播。
    assert jobs["archive-lifecycle"].interval_seconds == 101
    # 保证内部不变量成立，避免无效状态继续传播。
    assert jobs["gateway-recovery"].runner.__module__ == "app.domains.accounting.gateway_workers"


# 业务意图：验证 方法 test_invalid_ownership_configuration_is_rejected 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize("updates", [{"POLLER_LEASE_SECONDS": 0}, {"POLLER_DB_MAX_OVERFLOW": -1}])
def test_invalid_ownership_configuration_is_rejected(updates) -> None:
    """验证 方法 test_invalid_ownership_configuration_is_rejected 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 Poller 完成当前阶段的外部交互或状态处理。
        Poller((), config=Settings(DEBUG=True, **updates))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError):
        # 调用 get_jobs 完成当前阶段的外部交互或状态处理。
        get_jobs(Settings(DEBUG=True, ACCOUNT_QUOTA_POLL_SCAN_SECONDS=0))


# 业务意图：为测试场景构造 方法 ownership 所需的输入、状态或替身。
@pytest.fixture
def ownership(monkeypatch):
    """为测试场景构造 方法 ownership 所需的输入、状态或替身。"""
    # 调用 JobClaim 获取 claim，供后续业务分支继续处理。
    claim = JobClaim("poller:test", "owner", 100, 10)
    # 调用 AsyncMock 获取 acquire，供后续业务分支继续处理。
    acquire = AsyncMock(return_value=(claim, 0))
    # 准备 (renew, complete, release)，作为当前流程的中间状态或输出数据。
    renew, complete, release = AsyncMock(return_value=True), AsyncMock(), AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "claim_job", acquire)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "renew_job", renew)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "complete_job", complete)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "release_job", release)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return claim, acquire, renew, complete, release


# 业务意图：验证 方法 test_success_is_recorded_after_execution_and_duplicates_do_no_work 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_success_is_recorded_after_execution_and_duplicates_do_no_work(ownership) -> None:
    """验证 方法 test_success_is_recorded_after_execution_and_duplicates_do_no_work 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (claim, acquire, renew, complete, release)，作为当前流程的中间状态或输出数据。
    claim, acquire, renew, complete, release = ownership

    # 业务意图：为测试场景构造 方法 runner 所需的输入、状态或替身。
    async def runner():
        """为测试场景构造 方法 runner 所需的输入、状态或替身。"""
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        complete.assert_not_awaited()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 1

    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 10, runner)
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller((job,))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await poller.run_once(job) == 0
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    complete.assert_awaited_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert complete.await_args.args[0] == claim
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    release.assert_not_awaited()
    # 准备 acquire.return_value，作为当前流程的中间状态或输出数据。
    acquire.return_value = (None, 9)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await poller.run_once(Job("test", 10, AsyncMock(side_effect=AssertionError("duplicate")))) == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert renew.await_count == 1


# 业务意图：验证 方法 test_failed_pass_releases_ownership_without_advancing_success 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_failed_pass_releases_ownership_without_advancing_success(ownership) -> None:
    """验证 方法 test_failed_pass_releases_ownership_without_advancing_success 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (claim, _acquire, _renew, complete, release)，作为当前流程的中间状态或输出数据。
    claim, _acquire, _renew, complete, release = ownership
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 10, AsyncMock(side_effect=ConnectionError("temporary")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ConnectionError):
        # 调用 run_once 完成当前阶段的外部交互或状态处理。
        await Poller((job,)).run_once(job)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    complete.assert_not_awaited()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    release.assert_awaited_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert release.await_args.args[0] == claim
    # 保证内部不变量成立，避免无效状态继续传播。
    assert release.await_args.kwargs["error_code"] == "ConnectionError"


# 业务意图：验证 方法 test_failed_ownership_check_prevents_execution 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_failed_ownership_check_prevents_execution(ownership) -> None:
    """验证 方法 test_failed_ownership_check_prevents_execution 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (_claim, _acquire, renew, complete, _release)，作为当前流程的中间状态或输出数据。
    _claim, _acquire, renew, complete, _release = ownership
    # 准备 renew.return_value，作为当前流程的中间状态或输出数据。
    renew.return_value = False
    # 调用 AsyncMock 获取 runner，供后续业务分支继续处理。
    runner = AsyncMock()
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 10, runner)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(LeaseLostError):
        # 调用 run_once 完成当前阶段的外部交互或状态处理。
        await Poller((job,)).run_once(job)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    runner.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    complete.assert_not_awaited()


# 业务意图：验证 方法 test_stop_during_claim_prevents_new_business_work 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_stop_during_claim_prevents_new_business_work(ownership) -> None:
    """验证 方法 test_stop_during_claim_prevents_new_business_work 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (claim, acquire, _renew, complete, release)，作为当前流程的中间状态或输出数据。
    claim, acquire, _renew, complete, release = ownership
    # 调用 AsyncMock 获取 runner，供后续业务分支继续处理。
    runner = AsyncMock()
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 10, runner)
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller((job,))

    # 业务意图：为测试场景构造 方法 stop_while_claiming 所需的输入、状态或替身。
    async def stop_while_claiming(*args, **kwargs):
        """为测试场景构造 方法 stop_while_claiming 所需的输入、状态或替身。"""
        # 调用 stop 完成当前阶段的外部交互或状态处理。
        poller.stop()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return claim, 0

    # 准备 acquire.side_effect，作为当前流程的中间状态或输出数据。
    acquire.side_effect = stop_while_claiming
    # 调用 run_once 完成当前阶段的外部交互或状态处理。
    await poller.run_once(job)
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    runner.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    complete.assert_not_awaited()
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    release.assert_awaited_once_with(claim)


# 业务意图：验证 方法 test_one_failing_job_does_not_block_a_different_job 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_one_failing_job_does_not_block_a_different_job(monkeypatch) -> None:
    """验证 方法 test_one_failing_job_does_not_block_a_different_job 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 calls，作为当前流程的中间状态或输出数据。
    calls = []
    # 准备 jobs，作为当前流程的中间状态或输出数据。
    jobs = (Job("failed", 10, AsyncMock()), Job("healthy", 10, AsyncMock()))
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller(jobs)

    # 业务意图：为测试场景构造 方法 run_once 所需的输入、状态或替身。
    async def run_once(job):
        """为测试场景构造 方法 run_once 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        calls.append(job.name)
        # 根据 job.name == 'failed' 选择对应业务分支。
        if job.name == "failed":
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ConnectionError("temporary")
        # 调用 stop 完成当前阶段的外部交互或状态处理。
        poller.stop()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 10

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(poller, "run_once", run_once)
    # 调用 wait_for 完成当前阶段的外部交互或状态处理。
    await asyncio.wait_for(poller.run(), 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert calls == ["failed", "healthy"]


# 业务意图：验证 方法 test_shutdown_joins_work_and_releases_cancelled_claims 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
@pytest.mark.parametrize("graceful", [False, True])
async def test_shutdown_joins_work_and_releases_cancelled_claims(ownership, graceful) -> None:
    """验证 方法 test_shutdown_joins_work_and_releases_cancelled_claims 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (claim, _acquire, _renew, complete, release)，作为当前流程的中间状态或输出数据。
    claim, _acquire, _renew, complete, release = ownership
    # 准备 (entered, finish, exited)，作为当前流程的中间状态或输出数据。
    entered, finish, exited = asyncio.Event(), asyncio.Event(), asyncio.Event()

    # 业务意图：为测试场景构造 方法 runner 所需的输入、状态或替身。
    async def runner():
        """为测试场景构造 方法 runner 所需的输入、状态或替身。"""
        # 调用 set 完成当前阶段的外部交互或状态处理。
        entered.set()
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 wait 完成当前阶段的外部交互或状态处理。
            await finish.wait()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 set 完成当前阶段的外部交互或状态处理。
            exited.set()

    # 调用 model_copy 获取 config，供后续业务分支继续处理。
    config = Settings(DEBUG=True).model_copy(update={"POLLER_GRACEFUL_SHUTDOWN_SECONDS": 0.05})
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 10, runner)
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller((job,), config=config)
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(poller.run())
    # 调用 wait_for 完成当前阶段的外部交互或状态处理。
    await asyncio.wait_for(entered.wait(), 1)
    # 调用 stop 完成当前阶段的外部交互或状态处理。
    poller.stop()
    # 根据 graceful 选择对应业务分支。
    if graceful:
        # 调用 set 完成当前阶段的外部交互或状态处理。
        finish.set()
    # 调用 wait_for 完成当前阶段的外部交互或状态处理。
    await asyncio.wait_for(task, 1)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert exited.is_set()
    # 根据 graceful 选择对应业务分支。
    if graceful:
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        complete.assert_awaited_once()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert complete.await_args.args[0] == claim
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        release.assert_not_awaited()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        complete.assert_not_awaited()
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        release.assert_awaited_once()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert release.await_args.args[0] == claim
        # 保证内部不变量成立，避免无效状态继续传播。
        assert release.await_args.kwargs["error_code"] is None


# 业务意图：验证 方法 test_unexpected_job_loop_exit_fails_service_for_supervisor_restart 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_unexpected_job_loop_exit_fails_service_for_supervisor_restart(monkeypatch) -> None:
    """验证 方法 test_unexpected_job_loop_exit_fails_service_for_supervisor_restart 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller((Job("test", 10, AsyncMock()),))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(poller, "_run_job", AsyncMock())
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError, match="exited unexpectedly"):
        # 调用 wait_for 完成当前阶段的外部交互或状态处理。
        await asyncio.wait_for(poller.run(), 1)
