"""运行相互独立的周期性后台扫描，并维护可续租的持久任务所有权。"""

# 模块说明：实现 runtime 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 runtime 使用标准接口完成其职责
import asyncio

# 装配 suppress 依赖，使 runtime 使用标准接口完成其职责
from contextlib import suppress

# 装配 json 依赖，使 runtime 使用标准接口完成其职责
import json

# 装配 logging 依赖，使 runtime 使用标准接口完成其职责
import logging

# 装配 os 依赖，使 runtime 使用标准接口完成其职责
import os

# 装配 socket 依赖，使 runtime 使用标准接口完成其职责
import socket

# 装配 perf_counter 依赖，使 runtime 使用标准接口完成其职责
from time import perf_counter

# 复用共享边界 app.background，避免在本模块复制其规则
from app.background import claims

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import ItemLogSampler, pass_log_context

# 复用共享边界 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用共享边界 app.background.results，避免在本模块复制其规则
from app.background.results import collect_pass_counts

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import Settings, settings

# 复用共享边界 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import run_with_lease


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.scheduled_tasks.poller")


# 业务意图：在一个进程内并行运行启用的业务 pass，并通过 MySQL claim 协调副本。
class Poller:
    """在一个进程内并行运行启用的业务 pass，并通过 MySQL claim 协调副本。

    每个 job 自己拥有循环和退避时间；一个 job 的异常只影响该 job 的下一次检查，
    不会直接结束其他 job 的循环。
    """

    # 业务意图：校验任务注册表和 Poller 配置；在 ``run`` 前不创建后台任务。
    def __init__(self, jobs: tuple[Job, ...], *, config: Settings = settings) -> None:
        """校验任务注册表和 Poller 配置；在 ``run`` 前不创建后台任务。"""

        # 配置校验包含租约、连接池和重试参数，必须在启动任务前失败。
        config.validate_poller_config()
        # 同一进程内的重复名称会共享数据库键，无法形成可区分的执行循环。
        if len({job.name for job in jobs}) != len(jobs):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("poller job names must be unique")
        # 准备 self.jobs，作为当前流程的中间状态或输出数据。
        self.jobs = jobs
        # 准备 self.config，作为当前流程的中间状态或输出数据。
        self.config = config
        # 调用 Event 获取 self.stop_event，供后续业务分支继续处理。
        self.stop_event = asyncio.Event()
        # 准备 self.owner，作为当前流程的中间状态或输出数据。
        self.owner = f"{socket.gethostname()}:{os.getpid()}"
        # 准备 self._empty_runs，作为当前流程的中间状态或输出数据。
        self._empty_runs: dict[str, int] = {}
        # 调用 ItemLogSampler 获取 self._item_log_sampler，供后续业务分支继续处理。
        self._item_log_sampler = ItemLogSampler(config.POLLER_ITEM_LOG_REPEAT_SECONDS)

    # 业务意图：执行一个到期 job，并返回下一次检查前的建议等待秒数。
    async def run_once(self, job: Job) -> float:
        """执行一个到期 job，并返回下一次检查前的建议等待秒数。

        领取成功后先确认没有收到停止信号，再在续租保护下运行 runner；异常、取消
        或租约丢失都会进入 release 流程，成功路径才完成当前时间槽。
        """

        # disabled 任务仍返回其配置间隔，让外层调用可安全地直接调用 run_once；此时不领取也不执行业务。
        if not job.enabled:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return float(job.interval_seconds)
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # claim_job 负责跨进程互斥、时间槽到期判断和失败退避。
            claim, delay = await claims.claim_job(
                job.name,
                job.interval_seconds,
                lease_seconds=self.config.POLLER_LEASE_SECONDS,
                retry_seconds=self.config.POLLER_RETRY_SECONDS,
                owner=self.owner,
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 领取失败通常是数据库/配置故障；记录后重新抛出，由 _run_job 统一采用重试间隔。
            logger.exception("job claim failed name=%s owner=%s", job.log_name, self.owner)
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # None 表示未到期或仍被其他 owner 持有，不应调用业务 runner。
        if claim is None:
            # 调用 debug 完成当前阶段的外部交互或状态处理。
            logger.debug("job skipped name=%s reason=not_due_or_owned retry_in_seconds=%.3f", job.log_name, delay)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return delay
        # 停止可能发生在 claim 返回之后；释放刚领取的 owner，阻止停止阶段启动新的业务工作。
        if self.stop_event.is_set():
            # 调用 release_job 完成当前阶段的外部交互或状态处理。
            await claims.release_job(claim)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return 0.0
        # 调用 perf_counter 获取 started，供后续业务分支继续处理。
        started = perf_counter()

        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with (
            collect_pass_counts() as counts,
            pass_log_context(job.log_name, claim.pass_id, self.owner, self._item_log_sampler),
        ):
            # 业务意图：运行业务 runner，并在成功返回后提交当前 claim 的完成结果。
            async def execute() -> dict:
                """运行业务 runner，并在成功返回后提交当前 claim 的完成结果。"""

                # runner 的显式返回计数先并入上下文，再由 complete_job 持久化最终 pass 结果。
                result = await job.runner()
                # 调用 adopt_returned_counts 完成当前阶段的外部交互或状态处理。
                counts.adopt_returned_counts(result)
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return await claims.complete_job(claim, counts, duration_ms=(perf_counter() - started) * 1000)

            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # run_with_lease 先续租，再同时等待 runner 与续租心跳；心跳失败会取消 runner。
                logger.debug(
                    "job started name=%s pass_id=%s slot=%s owner=%s",
                    job.log_name,
                    claim.pass_id,
                    claim.slot,
                    self.owner,
                )
                # 调用 run_with_lease 获取 finished，供后续业务分支继续处理。
                finished = await run_with_lease(
                    execute,
                    renew=lambda: claims.renew_job(claim, self.config.POLLER_LEASE_SECONDS),
                    interval=self.config.POLLER_LEASE_SECONDS / 3,
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except BaseException as exc:
                # CancelledError 表示外部停止/取消，不作为业务错误码；其他异常安排可重试的失败退避。
                cancelled = isinstance(exc, asyncio.CancelledError)
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 释放本次 owner 最多等待一个重试周期；释放自身失败仍允许租约过期后恢复。
                    await asyncio.wait_for(
                        claims.release_job(
                            claim,
                            counts=counts,
                            error_code=None if cancelled else type(exc).__name__,
                            duration_ms=(perf_counter() - started) * 1000,
                            retry_seconds=0 if cancelled else self.config.POLLER_RETRY_SECONDS,
                        ),
                        timeout=self.config.POLLER_RETRY_SECONDS,
                    )
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except Exception:
                    # 清理失败不应遮蔽原始 runner/租约异常，后续 claim 会依赖租约过期恢复。
                    logger.exception("job release failed name=%s; lease expiry allows recovery", job.log_name)
                # 取消只记信息日志，其他异常保留堆栈以便诊断；随后重新抛给 _run_job。
                logger.log(
                    logging.INFO if cancelled else logging.ERROR,
                    "job %s name=%s pass_id=%s owner=%s duration_ms=%.3f counts=%s",
                    "cancelled" if cancelled else "failed",
                    job.log_name,
                    claim.pass_id,
                    self.owner,
                    (perf_counter() - started) * 1000,
                    json.dumps(counts.to_dict(), sort_keys=True),
                    exc_info=not cancelled,
                )
                # 显式终止当前流程并向上层传递可识别的错误。
                raise
        # 空跑时递增连续次数，出现业务项时清零；非空或达到采样周期才输出完成日志，避免空跑刷屏。
        self._empty_runs[job.name] = self._empty_runs.get(job.name, 0) + 1 if counts.empty else 0
        # 准备 empty_run，作为当前流程的中间状态或输出数据。
        empty_run = self._empty_runs[job.name]
        # 根据 not counts.empty or empty_run == 1 or empty_run % self.config.POLLER_EMPTY_LOG_EV… 选择对应业务分支。
        if not counts.empty or empty_run == 1 or empty_run % self.config.POLLER_EMPTY_LOG_EVERY == 0:
            # 有业务失败时使用 WARNING，否则使用 INFO；只有 dict 完成结果才提供 next_run_at。
            logger.log(
                logging.WARNING if counts.failed else logging.INFO,
                "job finished name=%s pass_id=%s slot=%s owner=%s outcome=%s duration_ms=%.3f "
                "next_run_at=%s counts=%s empty_run=%s",
                job.log_name,
                claim.pass_id,
                claim.slot,
                self.owner,
                counts.outcome,
                (perf_counter() - started) * 1000,
                finished.get("next_run_at") if isinstance(finished, dict) else None,
                json.dumps(counts.to_dict(), sort_keys=True),
                empty_run,
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return 0.0

    # 业务意图：独立循环执行一个 job，失败时只延迟该 job 的下一次尝试。
    async def _run_job(self, job: Job) -> None:
        """独立循环执行一个 job，失败时只延迟该 job 的下一次尝试。"""

        # stop_event 是循环的唯一正常结束条件；run_once 的异常会转成重试等待而不退出循环。
        while not self.stop_event.is_set():
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 run_once 获取 delay，供后续业务分支继续处理。
                delay = await self.run_once(job)
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception:
                # 领取、业务或清理异常已在 run_once 记录；统一采用配置的失败重试间隔。
                delay = self.config.POLLER_RETRY_SECONDS
            # 根据 delay > 0 选择对应业务分支。
            if delay > 0:
                # 到期前等待或收到 stop_event；wait_for 超时表示该轮等待结束，继续下一次领取。
                with suppress(TimeoutError):
                    # 正常等待到期不是错误，下一轮立即检查任务是否可领取。
                    await asyncio.wait_for(self.stop_event.wait(), timeout=delay)

    # 业务意图：启动所有启用 job，并在停止时先优雅等待再取消剩余任务。
    async def run(self) -> None:
        """启动所有启用 job，并在停止时先优雅等待再取消剩余任务。"""

        # 逐项记录最终用于本进程的启用状态和间隔，便于核对配置筛选结果。
        for job in self.jobs:
            # 调用 info 完成当前阶段的外部交互或状态处理。
            logger.info(
                "job configured name=%s enabled=%s interval_seconds=%s owner=%s",
                job.log_name,
                job.enabled,
                job.interval_seconds,
                self.owner,
            )
        # 调用 info 完成当前阶段的外部交互或状态处理。
        logger.info(
            "poller configured owner=%s pool_size=%s max_overflow=%s lease_seconds=%s "
            "empty_log_every=%s item_log_repeat_seconds=%s",
            self.owner,
            self.config.POLLER_DB_POOL_SIZE,
            self.config.POLLER_DB_MAX_OVERFLOW,
            self.config.POLLER_LEASE_SECONDS,
            self.config.POLLER_EMPTY_LOG_EVERY,
            self.config.POLLER_ITEM_LOG_REPEAT_SECONDS,
        )
        # 只有 enabled job 创建执行 task；stopping task 单独等待外部 stop 信号。
        tasks = [asyncio.create_task(self._run_job(job), name=f"poller:{job.name}") for job in self.jobs if job.enabled]
        # 调用 create_task 获取 stopping，供后续业务分支继续处理。
        stopping = asyncio.create_task(self.stop_event.wait())
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 任一 job 意外结束会唤醒 wait；正常停止则由 stop_event 先完成。
            done, _ = await asyncio.wait([stopping, *tasks], return_when=asyncio.FIRST_COMPLETED)
            # 没有 stop 信号却有完成 task，说明循环异常退出，抛错让进程监管器重启。
            if not self.stop_event.is_set():
                # 显式终止当前流程并向上层传递可识别的错误。
                raise RuntimeError(f"Poller job loop exited unexpectedly: {next(iter(done)).get_name()}")
            # 收到停止后给运行中的 job 配置的宽限时间，以便 runner 自己收尾并释放 claim。
            if tasks:
                # 调用 wait 完成当前阶段的外部交互或状态处理。
                await asyncio.wait(tasks, timeout=self.config.POLLER_GRACEFUL_SHUTDOWN_SECONDS)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 无论正常停止还是意外异常，都设置 stop_event 并取消尚未完成的 task。
            self.stop()
            # 遍历 [stopping, *tasks]，逐项执行当前集合的处理逻辑。
            for task in [stopping, *tasks]:
                # 已完成任务无需再次取消；未完成任务必须取消，避免事件循环泄漏后台工作。
                if not task.done():
                    # 调用 cancel 完成当前阶段的外部交互或状态处理。
                    task.cancel()
            # 等待所有 task 的取消/异常收尾；return_exceptions 防止清理阶段遮蔽原异常。
            await asyncio.gather(stopping, *tasks, return_exceptions=True)

    # 业务意图：设置停止事件，唤醒等待中的 job 并让 ``run`` 进入收尾阶段。
    def stop(self) -> None:
        """设置停止事件，唤醒等待中的 job 并让 ``run`` 进入收尾阶段。"""

        # run_once 不会因该调用强行中断正在执行的 runner；外层 run 的宽限/取消负责后续生命周期。
        self.stop_event.set()
