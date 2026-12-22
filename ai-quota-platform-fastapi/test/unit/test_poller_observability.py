"""Business counters, task selection and process-safe log routing."""

# 模块说明：实现 test_poller_observability 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_poller_observability 使用标准接口完成其职责
import asyncio

# 装配 json 依赖，使 test_poller_observability 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 test_poller_observability 使用标准接口完成其职责
import logging

# 装配 RotatingFileHandler 依赖，使 test_poller_observability 使用标准接口完成其职责
from logging.handlers import RotatingFileHandler

# 装配 Path 依赖，使 test_poller_observability 使用标准接口完成其职责
from pathlib import Path

# 装配 subprocess 依赖，使 test_poller_observability 使用标准接口完成其职责
import subprocess

# 装配 sys 依赖，使 test_poller_observability 使用标准接口完成其职责
import sys

# 装配 AsyncMock 依赖，使 test_poller_observability 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_poller_observability 使用标准接口完成其职责
import pytest

# 复用真实实现 app.background，避免在本模块复制其规则
from app.background import claims

# 复用真实实现 app.background.claims，避免在本模块复制其规则
from app.background.claims import JobClaim

# 复用真实实现 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job, get_jobs

# 复用真实实现 app.background.results，避免在本模块复制其规则
from app.background.results import collect_pass_counts, record_pass_counts

# 复用真实实现 app.background.runtime，避免在本模块复制其规则
from app.background.runtime import Poller

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.core.scheduled_logging，避免在本模块复制其规则
from app.core.scheduled_logging import configure_scheduled_task_logging


# 业务意图：验证 方法 test_selection_disables_only_requested_jobs_and_rejects_unknown_names 覆盖的业务场景、约束条件和异常边界。
def test_selection_disables_only_requested_jobs_and_rejects_unknown_names() -> None:
    """验证 方法 test_selection_disables_only_requested_jobs_and_rejects_unknown_names 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 get_jobs 获取 jobs，供后续业务分支继续处理。
    jobs = get_jobs(
        Settings(
            DEBUG=True,
            POLLER_ENABLED_JOBS="business-outbox,local-inference-health",
            POLLER_DISABLED_JOBS="local-inference-health",
        )
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(jobs) == 17
    # 保证内部不变量成立，避免无效状态继续传播。
    assert [job.name for job in jobs if job.enabled] == ["business-outbox"]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not any(job.enabled for job in get_jobs(Settings(DEBUG=True, POLLER_ENABLED_JOBS="")))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="Unknown Poller job"):
        # 调用 get_jobs 完成当前阶段的外部交互或状态处理。
        get_jobs(Settings(DEBUG=True, POLLER_DISABLED_JOBS="local-inferene-health"))


# 业务意图：验证 方法 test_retired_settings_cannot_silently_change_scheduling 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.parametrize(
    "key", ["ACCOUNT_PROBE_INTERVAL_SECONDS", "BACKGROUND_PIPELINE_INTERVAL_SECONDS", "LOCAL_INFERENCE_HEALTH_ENABLED"]
)
def test_retired_settings_cannot_silently_change_scheduling(key: str) -> None:
    """验证 方法 test_retired_settings_cannot_silently_change_scheduling 覆盖的业务场景、约束条件和异常边界。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="Retired Poller settings"):
        # 调用 get_jobs 完成当前阶段的外部交互或状态处理。
        get_jobs(Settings(DEBUG=True, **{key: 1800}))


# 业务意图：验证 方法 test_concurrent_jobs_have_isolated_counts_while_children_share_their_pass 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_concurrent_jobs_have_isolated_counts_while_children_share_their_pass() -> None:
    """验证 方法 test_concurrent_jobs_have_isolated_counts_while_children_share_their_pass 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 Barrier 获取 barrier，供后续业务分支继续处理。
    barrier = asyncio.Barrier(2)

    # 业务意图：为测试场景构造 方法 measure 所需的输入、状态或替身。
    async def measure(failed: bool):
        """为测试场景构造 方法 measure 所需的输入、状态或替身。"""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with collect_pass_counts() as counts:
            # 调用 wait 完成当前阶段的外部交互或状态处理。
            await barrier.wait()

            # 业务意图：为测试场景构造 方法 child 所需的输入、状态或替身。
            async def child():
                """为测试场景构造 方法 child 所需的输入、状态或替身。"""
                # 调用 sleep 完成当前阶段的外部交互或状态处理。
                await asyncio.sleep(0)
                # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                record_pass_counts(claimed=1, succeeded=int(not failed), failed=int(failed))

            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with asyncio.TaskGroup() as group:
                # 遍历 range(3)，逐项执行当前集合的处理逻辑。
                for _ in range(3):
                    # 调用 create_task 完成当前阶段的外部交互或状态处理。
                    group.create_task(child())
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return counts.to_dict()

    # 调用 gather 获取 (good, bad)，供后续业务分支继续处理。
    good, bad = await asyncio.gather(measure(False), measure(True))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (good["claimed"], good["succeeded"], good["failed"]) == (3, 3, 0)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (bad["claimed"], bad["succeeded"], bad["failed"]) == (3, 0, 3)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert not counts.reported


# 业务意图：为测试场景构造 方法 fake_ownership 所需的输入、状态或替身。
@pytest.fixture
def fake_ownership(monkeypatch, caplog):
    """为测试场景构造 方法 fake_ownership 所需的输入、状态或替身。"""
    # 调用 JobClaim 获取 claim，供后续业务分支继续处理。
    claim = JobClaim("poller:test", "owner", 100, 60)
    # 调用 AsyncMock 获取 acquire，供后续业务分支继续处理。
    acquire = AsyncMock(return_value=(claim, 0))
    # 调用 AsyncMock 获取 complete，供后续业务分支继续处理。
    complete = AsyncMock(return_value={"next_run_at": "2026-09-06T01:00:00Z"})
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "claim_job", acquire)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "renew_job", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "complete_job", complete)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(claims, "release_job", AsyncMock())
    # 调用 getLogger 获取 logger，供后续业务分支继续处理。
    logger = logging.getLogger("app.scheduled_tasks.poller")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(logger, "propagate", False)
    # 调用 addHandler 完成当前阶段的外部交互或状态处理。
    logger.addHandler(caplog.handler)
    # 调用 set_level 完成当前阶段的外部交互或状态处理。
    caplog.set_level(logging.INFO, logger=logger.name)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield acquire, complete
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 removeHandler 完成当前阶段的外部交互或状态处理。
        logger.removeHandler(caplog.handler)


# 业务意图：验证 方法 test_returned_business_failures_are_visible_in_log_and_persisted_counts 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_returned_business_failures_are_visible_in_log_and_persisted_counts(fake_ownership, caplog) -> None:
    """验证 方法 test_returned_business_failures_are_visible_in_log_and_persisted_counts 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (_, complete)，作为当前流程的中间状态或输出数据。
    _, complete = fake_ownership
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 60, AsyncMock(return_value={"claimed": 3, "completed": 0, "failed": 3}))
    # 调用 run_once 完成当前阶段的外部交互或状态处理。
    await Poller((job,)).run_once(job)
    # 准备 counts，作为当前流程的中间状态或输出数据。
    counts = complete.await_args.args[1]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.failed == 3 and counts.succeeded == 0 and counts.outcome == "failed"
    # 准备 summaries，作为当前流程的中间状态或输出数据。
    summaries = [record for record in caplog.records if "job finished" in record.message]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(summaries) == 1 and summaries[0].levelno == logging.WARNING
    # 保证内部不变量成立，避免无效状态继续传播。
    assert '"failed": 3' in summaries[0].message and "outcome=failed" in summaries[0].message
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "pass_id=" in summaries[0].message and "next_run_at=" in summaries[0].message


# 业务意图：验证 方法 test_empty_pass_sampling_keeps_every_persistent_result 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_empty_pass_sampling_keeps_every_persistent_result(fake_ownership, caplog) -> None:
    """验证 方法 test_empty_pass_sampling_keeps_every_persistent_result 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (_, complete)，作为当前流程的中间状态或输出数据。
    _, complete = fake_ownership

    # 业务意图：为测试场景构造 方法 empty 所需的输入、状态或替身。
    async def empty():
        """为测试场景构造 方法 empty 所需的输入、状态或替身。"""
        # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
        record_pass_counts(claimed=0)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0

    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 60, empty)
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller((job,), config=Settings(DEBUG=True, POLLER_EMPTY_LOG_EVERY=10))
    # 遍历 range(20)，逐项执行当前集合的处理逻辑。
    for _ in range(20):
        # 调用 run_once 完成当前阶段的外部交互或状态处理。
        await poller.run_once(job)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert complete.await_count == 20
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len([record for record in caplog.records if "job finished" in record.message]) == 3


# 业务意图：验证 方法 test_disabled_jobs_never_claim_or_call_business_code 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_disabled_jobs_never_claim_or_call_business_code(fake_ownership) -> None:
    """验证 方法 test_disabled_jobs_never_claim_or_call_business_code 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (acquire, _)，作为当前流程的中间状态或输出数据。
    acquire, _ = fake_ownership
    # 调用 AsyncMock 获取 runner，供后续业务分支继续处理。
    runner = AsyncMock(side_effect=AssertionError("disabled job executed"))
    # 调用 Job 获取 job，供后续业务分支继续处理。
    job = Job("test", 60, runner, enabled=False)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await Poller((job,)).run_once(job) == 60
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    acquire.assert_not_awaited()
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    runner.assert_not_awaited()
    # 调用 Poller 获取 poller，供后续业务分支继续处理。
    poller = Poller((job,))
    # 调用 create_task 获取 task，供后续业务分支继续处理。
    task = asyncio.create_task(poller.run())
    # 调用 sleep 完成当前阶段的外部交互或状态处理。
    await asyncio.sleep(0)
    # 调用 stop 完成当前阶段的外部交互或状态处理。
    poller.stop()
    # 调用 wait_for 完成当前阶段的外部交互或状态处理。
    await asyncio.wait_for(task, 1)


# 业务意图：验证 方法 test_health_result_counts_unhealthy_endpoints_as_failures 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_health_result_counts_unhealthy_endpoints_as_failures(monkeypatch) -> None:
    """验证 方法 test_health_result_counts_unhealthy_endpoints_as_failures 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import local_inference_worker as worker

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_claim_local_probes", AsyncMock(side_effect=[[(1, "a"), (2, "b")], []]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_renew_probe_claim", AsyncMock(return_value=True))

    # 业务意图：为测试场景构造 方法 probe 所需的输入、状态或替身。
    async def probe(account_id, token):
        """为测试场景构造 方法 probe 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {"status": "healthy" if account_id == 1 else "unauthorized"}

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_run_probe_claim", probe)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await worker.run_local_inference_health_pass() == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (counts.claimed, counts.succeeded, counts.failed, counts.outcome) == (2, 1, 1, "partial")


# 业务意图：验证 方法 test_model_sync_business_failure_does_not_become_a_successful_item 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_model_sync_business_failure_does_not_become_a_successful_item(monkeypatch) -> None:
    """验证 方法 test_model_sync_business_failure_does_not_become_a_successful_item 覆盖的业务场景、约束条件和异常边界。"""

    # 复用真实实现 app.domains.supply，避免在本模块复制其规则
    from app.domains.supply import local_inference_worker as worker

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_claim_model_sync_tasks", AsyncMock(side_effect=[[(1, "a")], []]))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_renew_model_sync_claim", AsyncMock(return_value=True))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(worker, "_process_model_sync_claim", AsyncMock(return_value="failed"))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with collect_pass_counts() as counts:
        # 调用 run_local_inference_model_sync_pass 获取 result，供后续业务分支继续处理。
        result = await worker.run_local_inference_model_sync_pass()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result == {"claimed": 1, "completed": 1, "failed": 0}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert counts.succeeded == 0 and counts.failed == 1


# 业务意图：为测试场景构造 方法 isolated_scheduled_logger 所需的输入、状态或替身。
@pytest.fixture
def isolated_scheduled_logger():
    """为测试场景构造 方法 isolated_scheduled_logger 所需的输入、状态或替身。"""
    # 调用 getLogger 获取 logger，供后续业务分支继续处理。
    logger = logging.getLogger("app.scheduled_tasks")
    # 准备 (handlers, level, propagate)，作为当前流程的中间状态或输出数据。
    handlers, level, propagate = list(logger.handlers), logger.level, logger.propagate
    # 准备 logger.handlers，作为当前流程的中间状态或输出数据。
    logger.handlers = []
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield logger
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 遍历 logger.handlers，逐项执行当前集合的处理逻辑。
        for handler in logger.handlers:
            # 调用 close 完成当前阶段的外部交互或状态处理。
            handler.close()
        # 准备 logger.handlers，作为当前流程的中间状态或输出数据。
        logger.handlers = handlers
        # 调用 setLevel 完成当前阶段的外部交互或状态处理。
        logger.setLevel(level)
        # 准备 logger.propagate，作为当前流程的中间状态或输出数据。
        logger.propagate = propagate


# 业务意图：验证 方法 test_logging_reconfiguration_replaces_yaml_handler_and_deduplicates 覆盖的业务场景、约束条件和异常边界。
def test_logging_reconfiguration_replaces_yaml_handler_and_deduplicates(tmp_path, isolated_scheduled_logger) -> None:
    """验证 方法 test_logging_reconfiguration_replaces_yaml_handler_and_deduplicates 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 logger，作为当前流程的中间状态或输出数据。
    logger = isolated_scheduled_logger
    # 调用 RotatingFileHandler 获取 old，供后续业务分支继续处理。
    old = RotatingFileHandler(tmp_path / "shared.log")
    # 调用 addHandler 完成当前阶段的外部交互或状态处理。
    logger.addHandler(old)
    # 调用 dict 获取 options，供后续业务分支继续处理。
    options = dict(
        debug=True,
        log_directory=str(tmp_path),
        log_filename="scheduled_tasks.log",
        max_bytes=1000,
        backup_count=2,
        output="file",
    )
    # 调用 configure_scheduled_task_logging 完成当前阶段的外部交互或状态处理。
    configure_scheduled_task_logging(**options)
    # 准备 handler，作为当前流程的中间状态或输出数据。
    handler = logger.handlers[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert old._closed and len(logger.handlers) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert Path(handler.baseFilename).name != "scheduled_tasks.log"
    # 调用 configure_scheduled_task_logging 完成当前阶段的外部交互或状态处理。
    configure_scheduled_task_logging(**options)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert logger.handlers == [handler]
    # 调用 info 完成当前阶段的外部交互或状态处理。
    logger.info("one record")
    # 调用 configure_scheduled_task_logging 完成当前阶段的外部交互或状态处理。
    configure_scheduled_task_logging(**{**options, "output": "stdout"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert handler._closed and len(logger.handlers) == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert logger.handlers[0].stream is sys.stdout


# 业务意图：验证 方法 test_two_real_processes_rotate_separate_files_without_losing_records 覆盖的业务场景、约束条件和异常边界。
def test_two_real_processes_rotate_separate_files_without_losing_records(tmp_path) -> None:
    """验证 方法 test_two_real_processes_rotate_separate_files_without_losing_records 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 child，作为当前流程的中间状态或输出数据。
    child = """
import json
import logging
import sys
from app.core.scheduled_logging import configure_scheduled_task_logging
logger = configure_scheduled_task_logging(
    debug=False, log_directory=sys.argv[1], log_filename='scheduled_tasks.log', max_bytes=100, backup_count=5
)
errors = []
for handler in logger.handlers:
    handler.handleError = lambda record: errors.append(type(sys.exception()).__name__)
print('READY', flush=True)
sys.stdin.readline()
for number in range(3):
    logger.info('record-%s ' + 'x' * 80, number)
logging.shutdown()
print(json.dumps(errors), flush=True)
"""
    # 准备 processes，作为当前流程的中间状态或输出数据。
    processes = []
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 遍历 range(2)，逐项执行当前集合的处理逻辑。
        for _ in range(2):
            # 调用 Popen 获取 process，供后续业务分支继续处理。
            process = subprocess.Popen(
                [sys.executable, "-B", "-c", child, str(tmp_path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            # 调用 append 完成当前阶段的外部交互或状态处理。
            processes.append(process)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert process.stdout.readline().strip() == "READY"
        # 遍历 processes，逐项执行当前集合的处理逻辑。
        for process in processes:
            # 调用 communicate 获取 (output, error)，供后续业务分支继续处理。
            output, error = process.communicate(input="RUN\n", timeout=10)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert process.returncode == 0, error
            # 保证内部不变量成立，避免无效状态继续传播。
            assert json.loads(output) == []
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 遍历 processes，逐项执行当前集合的处理逻辑。
        for process in processes:
            # 根据 process.poll() is None 选择对应业务分支。
            if process.poll() is None:
                # 调用 kill 完成当前阶段的外部交互或状态处理。
                process.kill()
                # 调用 communicate 完成当前阶段的外部交互或状态处理。
                process.communicate(timeout=5)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(list(tmp_path.glob("scheduled_tasks.*.log"))) == 2
    # 准备 lines，作为当前流程的中间状态或输出数据。
    lines = [
        line
        for path in tmp_path.glob("scheduled_tasks.*.log*")
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(lines) == 6
