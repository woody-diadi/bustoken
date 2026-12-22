"""只读共享后台任务进度，不启动 Poller 也不探测外部服务。"""

# 模块说明：实现 status 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 status 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Any 依赖，使 status 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用共享边界 app.background.claims，避免在本模块复制其规则
from app.background.claims import _database_now, parse_time, utc_text

# 复用共享边界 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.platform.models.background_task，避免在本模块复制其规则
from app.domains.platform.models.background_task import BackgroundTaskRun


# 业务意图：读取当前进程配置与所有副本共享的执行状态，并计算展示用任务状态。
async def read_job_status(jobs: tuple[Job, ...], *, overdue_grace_seconds: float = 5) -> dict[str, Any]:
    """读取当前进程配置与所有副本共享的执行状态，并计算展示用任务状态。

    ``overdue_grace_seconds`` 只影响 ``overdue`` 的展示判断，不会写回任务行或
    改变下一次实际领取时间。
    """

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 状态接口使用数据库时间，与 claim/lease 的时间基准保持一致。
        now = await _database_now(session)
        # 一次只读查询加载本次 jobs 对应的共享行，不为缺失任务创建记录。
        rows = list(
            (
                await session.scalars(
                    select(BackgroundTaskRun).where(
                        BackgroundTaskRun.idempotency_key.in_([f"poller:{job.name}" for job in jobs])
                    )
                )
            ).all()
        )
    # 准备 by_name，作为当前流程的中间状态或输出数据。
    by_name = {row.task_name: row for row in rows}
    # 准备 items，作为当前流程的中间状态或输出数据。
    items = []
    # 按调用方传入的完整注册表输出，既包含当前禁用任务，也包含从未运行的任务。
    for job in jobs:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = by_name.get(job.name)
        # 共享行存在且 result 是字典时读取进度，否则按无可解析进度处理。
        progress = row.result if row is not None and isinstance(row.result, dict) else {}
        # 调用 get 获取 last_result，供后续业务分支继续处理。
        last_result = progress.get("last_result", {})
        # 调用 parse_time 获取 next_run，供后续业务分支继续处理。
        next_run = parse_time(progress.get("retry_at"))
        # 完成记录可能只有 completed_slot；按记录当时的 interval 计算下一槽，再用当前 job 间隔对齐展示。
        if next_run is None and isinstance(progress.get("completed_slot"), int):
            # 准备 completed_at，作为当前流程的中间状态或输出数据。
            completed_at = progress["completed_slot"] * progress.get("interval_seconds", job.interval_seconds)
            # 调用 replace 获取 next_run，供后续业务分支继续处理。
            next_run = datetime.fromtimestamp(
                (completed_at // job.interval_seconds + 1) * job.interval_seconds, UTC
            ).replace(tzinfo=None)
        # 没有下一次重试或已完成的时间槽时，按任务更新时间判断是否逾期。
        if next_run is None and row is not None and row.status != "running":
            # 准备 next_run，作为当前流程的中间状态或输出数据。
            next_run = row.updated_at or row.created_at
        # 没有共享行说明从未领取；此分支不创建或修复任何状态。
        if row is None:
            # 准备 state，作为当前流程的中间状态或输出数据。
            state = "never_run"
        # running 行若租约仍在未来就是运行中，否则明确暴露 lease_expired，且运行中不展示 next_run。
        elif row.status == "running":
            # 租约过期仍保留 running 行，但状态改显示为 lease_expired，提醒领取器可接管。
            state = "running" if row.claim_expires_at is not None and row.claim_expires_at > now else "lease_expired"
            # 准备 next_run，作为当前流程的中间状态或输出数据。
            next_run = None
        # 非运行任务若下一次时间已超过 grace，则只在读模型上标 overdue。
        elif next_run is not None and next_run + timedelta(seconds=overdue_grace_seconds) < now:
            # 准备 state，作为当前流程的中间状态或输出数据。
            state = "overdue"
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 其余包括未来待运行、无足够时间判断的任务均显示 waiting。
            state = "waiting"
        # 调用 append 完成当前阶段的外部交互或状态处理。
        items.append(
            {
                "name": job.name,
                "enabled_here": job.enabled,
                "configured_interval_seconds": job.interval_seconds,
                "state": state,
                "lease_expires_at": utc_text(row.claim_expires_at)
                if row is not None and row.claim_expires_at
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else None,
                "next_run_at": utc_text(next_run) if next_run is not None else None,
                # 首次持久记录时间不会随重试刷新，供健康判断限制首次成功等待。
                "first_seen_at": utc_text(row.created_at) if row is not None and row.created_at else None,
                "last_attempt": progress.get("last_attempt"),
                "last_result": last_result or None,
                "last_success_at": progress.get("last_success_at"),
                "last_error_at": progress.get("last_error_at"),
                "last_error_code": progress.get("last_error_code"),
                "consecutive_failures": progress.get("consecutive_failures", 0),
            }
        )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return {"checked_at": utc_text(now), "jobs": items}
