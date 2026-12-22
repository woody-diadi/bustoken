"""Read-only Poller health decisions over the existing shared status snapshot."""

# 不创建任务、不续租、不执行 pass；多副本以同一任务最近进度为依据。
from __future__ import annotations

# 装配 asyncio 依赖，使 health 使用标准接口完成其职责
import asyncio

# 装配 datetime 依赖，使 health 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 health 使用标准接口完成其职责
from typing import Any

# 复用共享边界 app.background.claims，避免在本模块复制其规则
from app.background.claims import parse_time, utc_text

# 复用共享边界 app.background.registry，避免在本模块复制其规则
from app.background.registry import Job

# 复用共享边界 app.background.status，避免在本模块复制其规则
from app.background.status import read_job_status

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import Settings


def assess_job_status(
    snapshot: dict[str, Any], *, config: Settings, startup_at: datetime | None = None
) -> dict[str, Any]:
    """Apply bounded freshness/failure rules without changing the shared job records."""
    # 数据库时间与领取租约一致；外部启动时间必须固定且不得晚于数据库当前时间。
    now = parse_time(snapshot.get("checked_at"))
    # 用 now、startup_at 守住此处前置约束，不满足合法路径时立即拒绝继续
    if now is None or (startup_at is not None and startup_at > now):
        # 终止 assess_job_status 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("invalid health clock")
    # 保存 grace 的阶段状态，供 assess_job_status 后续判断与输出复用
    grace = startup_at is not None and (now - startup_at).total_seconds() <= config.POLLER_HEALTH_STARTUP_GRACE_SECONDS
    # 为 assess_job_status 固定 checks 的成员与顺序，后续处理以此集合为边界
    checks = []
    # 逐轮处理 snapshot，使 assess_job_status 按声明的范围推进
    for item in snapshot["jobs"]:
        # 本次 --jobs 选择定义预期任务；同名任务由任一副本执行都可满足要求。
        if not item["enabled_here"]:
            # 跳过本轮剩余步骤，继续处理下一个循环成员
            continue
        # 保存 state 的阶段状态，供 assess_job_status 后续判断与输出复用
        state = item["state"]
        # 经 item.get 取得 failures，供 assess_job_status 后续步骤使用
        failures = item.get("consecutive_failures", 0)
        # 经 parse_time 取得 success，供 assess_job_status 后续步骤使用
        success = parse_time(item.get("last_success_at"))
        # 保存 attempt 的阶段状态，供 assess_job_status 后续判断与输出复用
        attempt = item.get("last_attempt") or {}
        # 经 parse_time 取得 started，供 assess_job_status 后续步骤使用
        started = parse_time(attempt.get("started_at"))
        # 经 parse_time 取得 first_seen，供 assess_job_status 后续步骤使用
        first_seen = parse_time(item.get("first_seen_at"))
        # 经 max 取得 budget，供 assess_job_status 后续步骤使用
        budget = max(
            item["configured_interval_seconds"] * config.POLLER_HEALTH_STALE_INTERVALS,
            config.POLLER_HEALTH_MIN_SUCCESS_AGE_SECONDS,
        )
        # 元数据损坏不得落入“无异常”分支，错误细节仅转换为稳定分类。
        if (
            type(failures) is not int
            or failures < 0
            or (item.get("last_success_at") and success is None)
            or (item.get("first_seen_at") and first_seen is None)
            or any(value is not None and value > now for value in (success, started, first_seen))
        ):
            # 保存 reason 的阶段状态，供 assess_job_status 后续判断与输出复用
            reason = "invalid_progress"
        # 依据 failures、config.POLLER_HEALTH_FAILURE_THRESHOLD 区分处理路径，保证 assess_job_status 只执行适用分支
        elif failures >= config.POLLER_HEALTH_FAILURE_THRESHOLD:
            # 保存 reason 的阶段状态，供 assess_job_status 后续判断与输出复用
            reason = "repeated_failures"
        # 依据 state 区分处理路径，保证 assess_job_status 只执行适用分支
        elif state in {"lease_expired", "overdue"}:
            # 保存 reason 的阶段状态，供 assess_job_status 后续判断与输出复用
            reason = state
        # 依据 state 区分处理路径，保证 assess_job_status 只执行适用分支
        elif state == "never_run":
            # CLI 每次启动不会重置宽限期：仅接受运维固定传入的部署启动时间。
            reason = "starting" if grace else "never_run"
        # 依据 state 区分处理路径，保证 assess_job_status 只执行适用分支
        elif state not in {"running", "waiting"}:
            # 保存 reason 的阶段状态，供 assess_job_status 后续判断与输出复用
            reason = "invalid_progress"
        # 依据 success、budget、BinOp.total_seconds、now 区分处理路径，保证 assess_job_status 只执行适用分支
        elif success is not None and (now - success).total_seconds() > budget:
            # 租约持续续期不等于业务仍有进展，长时间无成功同样必须被发现。
            reason = "success_stale"
        # 依据 success 区分处理路径，保证 assess_job_status 只执行适用分支
        elif success is None:
            # 首轮真实运行允许有限执行时间；重复失败/重领不能永远获得启动宽限。
            reason = (
                "starting"
                if first_seen is not None
                and failures == 0
                and state == "running"
                and (now - first_seen).total_seconds() <= budget
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else "no_success"
            )
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 保存 reason 的阶段状态，供 assess_job_status 后续判断与输出复用
            reason = "retrying" if failures else state
        # 保存 healthy 的阶段状态，供 assess_job_status 后续判断与输出复用
        healthy = reason in {"starting", "retrying", "running", "waiting"}
        # 通过 checks.append 维护 assess_job_status 的阶段集合，使后续成员处理基于最新状态
        checks.append(
            {
                "name": item["name"],
                "healthy": healthy,
                "reason": reason,
                "consecutive_failures": failures,
                "last_success_at": utc_text(success) if success else None,
                "max_success_age_seconds": budget,
            }
        )
    # 显式空任务集合是禁用状态，不能伪装成有后台任务在工作。
    healthy = all(item["healthy"] for item in checks)
    # 保存 status 的阶段状态，供 assess_job_status 后续判断与输出复用
    status = "healthy" if healthy else "unhealthy"
    # 依据 checks 区分处理路径，保证 assess_job_status 只执行适用分支
    if not checks:
        # 保存 status 的阶段状态，供 assess_job_status 后续判断与输出复用
        status = "disabled"
    # 依据 healthy、any、item、checks 区分处理路径，保证 assess_job_status 只执行适用分支
    elif healthy and any(item["reason"] in {"starting", "retrying"} for item in checks):
        # 保存 status 的阶段状态，供 assess_job_status 后续判断与输出复用
        status = "degraded"
    # 将 status、healthy、checks、snapshot 交还调用方，作为 assess_job_status 的处理结果
    return {"status": status, "healthy": healthy, "checked_at": snapshot["checked_at"], "jobs": checks}


async def read_poller_health(
    jobs: tuple[Job, ...], *, config: Settings, startup_at: datetime | None = None
) -> dict[str, Any]:
    """Bound shared-state reads and return safe diagnostics on dependency failure."""
    # 超时覆盖数据库连接、时间与任务查询；不通过健康检查修改调度记录。
    try:
        # 把资源使用限定在 asyncio.timeout(config.POLLER_HEALTH_TIMEOUT_SECO… 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(config.POLLER_HEALTH_TIMEOUT_SECONDS):
            # 异步调用完成后保留 snapshot，供 read_poller_health 后续步骤使用
            snapshot = await read_job_status(jobs, overdue_grace_seconds=config.POLLER_LEASE_SECONDS)
            # 将 assess_job_status、snapshot、config、startup_at 交还调用方，作为 read_poller_health 的处理结果
            return assess_job_status(snapshot, config=config, startup_at=startup_at)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except TimeoutError:
        # 将 此分支约定的值 交还调用方，作为 read_poller_health 的处理结果
        return {"status": "unhealthy", "healthy": False, "reason": "check_timeout"}
    # 捕获此处列出的异常，按该分支的规则处理失败
    except Exception:
        # 配置/数据库/JSON 异常可能含私密细节，不原样输出到监控日志。
        return {"status": "unhealthy", "healthy": False, "reason": "check_failed"}
