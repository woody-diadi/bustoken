"""使用 MySQL 时间管理后台任务的领取、租约和调度时间槽。

每个任务以 ``poller:<name>`` 作为共享行键；claim token 将本次执行与旧执行隔离，
完成或失败释放时都必须再次通过该 token 的栅栏校验。
"""

# 模块说明：实现 claims 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 dataclass, field 依赖，使 claims 使用标准接口完成其职责
from dataclasses import dataclass, field

# 装配 UTC, datetime, timedelta 依赖，使 claims 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Any, cast 依赖，使 claims 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 claims 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Update, func, literal_column, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects.mysql import insert as mysql_insert

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.background.results，避免在本模块复制其规则
from app.background.results import PassCounts

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.platform.models.background_task，避免在本模块复制其规则
from app.domains.platform.models.background_task import BackgroundTaskRun

# 复用共享边界 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError


# 业务意图：表示一次扫描对共享任务行的暂时所有权。
@dataclass(frozen=True, slots=True)
class JobClaim:
    """表示一次扫描对共享任务行的暂时所有权。

    ``slot`` 和 ``interval_seconds`` 用于记录本次扫描对应的时间槽；``token``
    用于续租、完成和释放时识别当前所有者，``pass_id`` 用于把日志和持久化结果
    关联到本次具体执行。
    """

    # 准备 key，作为当前流程的中间状态或输出数据。
    key: str
    # 准备 token，作为当前流程的中间状态或输出数据。
    token: str
    # 准备 slot，作为当前流程的中间状态或输出数据。
    slot: int
    # 准备 interval_seconds，作为当前流程的中间状态或输出数据。
    interval_seconds: int
    # 调用 field 获取 pass_id，供后续业务分支继续处理。
    pass_id: str = field(default_factory=lambda: uuid4().hex)


# 业务意图：在取得任务行锁后读取数据库 UTC 时间。
async def _database_now(session: AsyncSession) -> datetime:
    """在取得任务行锁后读取数据库 UTC 时间。

    领取流程在调用方先等待行锁，再用这个时间计算租约起点，因此数据库锁等待
    不会被误算进新租约的有效时长。
    """

    # 当前查询使用 MySQL 的墙上时钟，并保持与模型中无时区 UTC 时间一致。
    return cast(datetime, await session.scalar(select(func.utc_timestamp(6))))


# 业务意图：把数据库保存的 UTC 时间序列化为带 ``Z`` 后缀的文本。
def utc_text(value: datetime) -> str:
    """把数据库保存的 UTC 时间序列化为带 ``Z`` 后缀的文本。"""

    # 数据库时间按 UTC 解释后再输出，避免轮询进程所在机器的本地时区参与格式化。
    return value.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")


# 业务意图：解析当前进度契约中的带时区文本，返回数据库使用的无时区 UTC。
def parse_time(value: object) -> datetime | None:
    """Parse timezone-qualified progress timestamps produced by utc_text."""

    # 非字符串值不能作为调度时间，返回 None 让调用方按没有该进度处理。
    if not isinstance(value, str):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 统一成无时区 UTC，供后续与数据库返回的 naive UTC 时间比较。
        parsed = datetime.fromisoformat(value)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None if parsed.tzinfo is None else parsed.astimezone(UTC).replace(tzinfo=None)
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except ValueError:
        # 非法值由健康检查识别为无效进度；缺值仍允许首次执行的空进度。
        return None


# 业务意图：领取当前任务最近一个到期时间槽，或返回再次检查前应等待的秒数。
async def claim_job(
    name: str,
    interval_seconds: int,
    *,
    lease_seconds: float,
    retry_seconds: float,
    owner: str = "",
) -> tuple[JobClaim | None, float]:
    """领取当前任务最近一个到期时间槽，或返回再次检查前应等待的秒数。

    领取、租约写入和进度更新在同一数据库事务中完成。返回 ``None`` 表示当前
    任务仍被其他执行者占有、处于失败退避期或当前时间槽已经完成；返回的延迟
    是调用方下一次检查时可使用的最短等待建议。
    """

    # 所有 Poller 进程通过同一幂等键竞争同一行，而不是为每个时间槽新增行。
    key = f"poller:{name}"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 先确保共享状态行存在；重复插入只保留已有状态，随后再锁行读取。
        statement = mysql_insert(BackgroundTaskRun).values(
            idempotency_key=key,
            task_name=name,
            status="pending",
            created_at=func.utc_timestamp(6),
            updated_at=func.utc_timestamp(6),
        )
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        await session.execute(statement.on_duplicate_key_update(idempotency_key=key))
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await session.scalar(
            select(BackgroundTaskRun).where(BackgroundTaskRun.idempotency_key == key).with_for_update()
        )
        # 插入和锁定使用同一事务，理论上应始终能读到刚确保存在的行。
        assert row is not None
        # 同一幂等键若已被其他任务名占用，继续写入会破坏任务边界，因此交给配置/数据错误处理。
        if row.task_name != name:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("poller key belongs to another job")
        # 调用 _database_now 获取 now，供后续业务分支继续处理。
        now = await _database_now(session)
        # 未过期的 claim 仍由其他执行者持有；不抢占，只建议在租约到期前再次检查。
        if row.claim_expires_at is not None and row.claim_expires_at > now:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None, min(retry_seconds, (row.claim_expires_at - now).total_seconds())
        # 用数据库 UTC 秒数计算当前时间槽，使不同进程使用同一槽边界。
        timestamp = now.replace(tzinfo=UTC).timestamp()
        # 准备 slot，作为当前流程的中间状态或输出数据。
        slot = int(timestamp) // interval_seconds
        # 首次认领的 pending 行没有结果，已有任务从持久化进度判断重试时间。
        progress = row.result if isinstance(row.result, dict) else {}
        # 调用 parse_time 获取 retry_at，供后续业务分支继续处理。
        retry_at = parse_time(progress.get("retry_at"))
        # 上次失败设置的退避尚未结束时不重新领取；延迟到 retry_at 后再试。
        if retry_at is not None and retry_at > now:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None, (retry_at - now).total_seconds()
        # 准备 completed_at，作为当前流程的中间状态或输出数据。
        completed_at = progress.get("completed_slot", -1) * progress.get("interval_seconds", interval_seconds)
        # 已完成槽位按其原始间隔换算；当前槽尚未到来时只返回到下一个槽的等待时间。
        if completed_at >= slot * interval_seconds:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return None, (completed_at // interval_seconds + 1) * interval_seconds - timestamp
        # 只有通过上述所有占用和时间槽检查后，才生成新的 token 并进入 running 状态。
        token = uuid4().hex
        # 准备 row.status，作为当前流程的中间状态或输出数据。
        row.status = "running"
        # 准备 row.claim_token，作为当前流程的中间状态或输出数据。
        row.claim_token = token
        # 准备 row.claim_expires_at，作为当前流程的中间状态或输出数据。
        row.claim_expires_at = now + timedelta(seconds=lease_seconds)
        # 调用 JobClaim 获取 claim，供后续业务分支继续处理。
        claim = JobClaim(key, token, slot, interval_seconds)
        # 调用 dict 获取 progress，供后续业务分支继续处理。
        progress = dict(progress)
        # 新一轮领取清除旧的失败退避，并留下本次尝试的审计信息供状态接口读取。
        progress.pop("retry_at", None)
        # 准备 progress['last_attempt']，作为当前流程的中间状态或输出数据。
        progress["last_attempt"] = {
            "pass_id": claim.pass_id,
            "owner": owner,
            "started_at": utc_text(now),
            "interval_seconds": interval_seconds,
        }
        # 准备 row.result，作为当前流程的中间状态或输出数据。
        row.result = progress
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return claim, 0.0


# 业务意图：构造续租/收尾共用的所有权谓词。
def _owned(claim: JobClaim) -> Update:
    """构造续租/收尾共用的所有权谓词。

    条件同时校验幂等键、running 状态、claim token 和数据库当前时间；任一不符
    都使更新影响零行，从而阻止旧执行者在接管后继续写入。
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return update(BackgroundTaskRun).where(
        BackgroundTaskRun.idempotency_key == claim.key,
        BackgroundTaskRun.status == "running",
        BackgroundTaskRun.claim_token == claim.token,
        BackgroundTaskRun.claim_expires_at > func.utc_timestamp(6),
    )


# 业务意图：使用数据库时间在单条更新中延长仍有效的 claim token。
async def renew_job(claim: JobClaim, lease_seconds: float) -> bool:
    """使用数据库时间在单条更新中延长仍有效的 claim token。"""

    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 新过期时间由数据库计算，且更新谓词会拒绝已过期或已被替换的所有者。
        result = await session.execute(
            _owned(claim).values(
                claim_expires_at=func.timestampadd(
                    literal_column("MICROSECOND"), int(lease_seconds * 1_000_000), func.utc_timestamp(6)
                )
            )
        )
        # 只有恰好更新当前任务行才算续租成功；零行表示租约已经丢失。
        return bool(cast(CursorResult, result).rowcount == 1)


# 业务意图：在当前 claim token 下原子保存进度和最近结果。
async def _finish_job(
    claim: JobClaim,
    *,
    complete: bool,
    counts: PassCounts,
    outcome: str,
    duration_ms: float,
    error_code: str | None,
    retry_seconds: float,
) -> dict[str, Any] | None:
    """在当前 claim token 下原子保存进度和最近结果。

    ``complete=True`` 会推进已完成时间槽并要求租约仍未过期；失败或取消释放则
    只写入下一次重试时间，不推进成功槽位。旧 owner 的非完成释放静默返回，完成
    则抛出 ``LeaseLostError`` 让调用方知道结果未被接受。
    """
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 调用 scalar 获取 row，供后续业务分支继续处理。
        row = await session.scalar(
            select(BackgroundTaskRun).where(BackgroundTaskRun.idempotency_key == claim.key).with_for_update()
        )
        # 调用 _database_now 获取 now，供后续业务分支继续处理。
        now = await _database_now(session)
        # 行不存在、状态已改变或 token 不一致时，本次执行已不是当前 owner。
        if row is None or row.status != "running" or row.claim_token != claim.token:
            # 完成结果必须确认所有权，否则不能把旧执行当成成功写入。
            if complete:
                # 显式终止当前流程并向上层传递可识别的错误。
                raise LeaseLostError("poller completion no longer owns its lease")
            # 旧 owner 的释放无需覆盖新 owner 的诊断和进度，直接报告未处理。
            return None
        # 完成还额外要求租约在数据库时间下仍有效；失败/取消释放可以记录退避。
        if complete and (row.claim_expires_at is None or row.claim_expires_at <= now):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LeaseLostError("poller completion no longer owns its lease")
        # 准备 progress，作为当前流程的中间状态或输出数据。
        progress = dict(row.result) if isinstance(row.result, dict) else {}
        # 调用 get 获取 attempt，供后续业务分支继续处理。
        attempt = progress.get("last_attempt", {})
        # 准备 failure，作为当前流程的中间状态或输出数据。
        failure = error_code is not None or counts.failed > 0
        # 显式异常码优先；没有异常码但有业务失败时使用稳定业务码，否则不写错误码。
        safe_code = error_code or ("BUSINESS_ITEMS_FAILED" if counts.failed else None)
        # 任务级异常或业务失败都会累积连续失败次数，并保留最近错误时间和代码。
        if failure:
            # 准备 progress['consecutive_failures']，作为当前流程的中间状态或输出数据。
            progress["consecutive_failures"] = int(progress.get("consecutive_failures", 0)) + 1
            # 调用 utc_text 获取 progress['last_error_at']，供后续业务分支继续处理。
            progress["last_error_at"] = utc_text(now)
            # 准备 progress['last_error_code']，作为当前流程的中间状态或输出数据。
            progress["last_error_code"] = safe_code
        # 没有失败且不是取消时，成功完成会清零连续失败并更新成功时间。
        elif outcome != "cancelled":
            # 准备 progress['consecutive_failures']，作为当前流程的中间状态或输出数据。
            progress["consecutive_failures"] = 0
            # 调用 utc_text 获取 progress['last_success_at']，供后续业务分支继续处理。
            progress["last_success_at"] = utc_text(now)
        # 根据 complete 选择对应业务分支。
        if complete:
            # 成功完成推进本次槽位；若当前时间已越过理论边界，下一次运行仍从 now 起算。
            progress.update(completed_slot=claim.slot, interval_seconds=claim.interval_seconds)
            # 调用 max 获取 next_run，供后续业务分支继续处理。
            next_run = max(
                now,
                datetime.fromtimestamp((claim.slot + 1) * claim.interval_seconds, UTC).replace(tzinfo=None),
            )
            # 调用 pop 完成当前阶段的外部交互或状态处理。
            progress.pop("retry_at", None)
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 释放失败/取消不推进 completed_slot，只设置短期重试时间。
            next_run = now + timedelta(seconds=retry_seconds)
            # 调用 utc_text 获取 progress['retry_at']，供后续业务分支继续处理。
            progress["retry_at"] = utc_text(next_run)
        # last_result 保存本次 pass 的计数、耗时、状态和下一次运行时间，供 status 只读展示。
        progress["last_result"] = {
            "pass_id": claim.pass_id,
            "owner": attempt.get("owner"),
            "started_at": attempt.get("started_at"),
            "finished_at": utc_text(now),
            "duration_ms": round(duration_ms, 3),
            "outcome": outcome,
            "error_code": safe_code,
            "counts": counts.to_dict(),
            "next_run_at": utc_text(next_run),
        }
        # 准备 row.result，作为当前流程的中间状态或输出数据。
        row.result = progress
        # 完成路径推进为 succeeded；释放路径保留 pending，使下一次 retry_at 仍可领取。
        row.status = "succeeded" if complete else "pending"
        # 准备 row.claim_token，作为当前流程的中间状态或输出数据。
        row.claim_token = None
        # 准备 row.claim_expires_at，作为当前流程的中间状态或输出数据。
        row.claim_expires_at = None
        # 提交由外层 session.begin 负责；返回值只在事务内生成，提交成功后才对外可见。
        return cast(dict[str, Any], progress["last_result"])


# 业务意图：完成当前扫描时间槽，并保留业务结果和计数。
async def complete_job(claim: JobClaim, counts: PassCounts | None = None, *, duration_ms: float = 0) -> dict[str, Any]:
    """完成当前扫描时间槽，并保留业务结果和计数。"""

    # 未传计数时表示 pass 没有显式报告项目，仍需生成可查询的 completed 结果。
    counts = counts or PassCounts()
    # 调用 _finish_job 获取 result，供后续业务分支继续处理。
    result = await _finish_job(
        claim,
        complete=True,
        counts=counts,
        outcome=counts.outcome,
        duration_ms=duration_ms,
        error_code=None,
        retry_seconds=0,
    )
    # complete=True 在当前 owner 下应返回结果；None 只属于非完成释放路径。
    assert result is not None
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：仅释放当前 owner，并记录取消/失败而不推进成功时间槽。
async def release_job(
    claim: JobClaim,
    *,
    counts: PassCounts | None = None,
    error_code: str | None = None,
    duration_ms: float = 0,
    retry_seconds: float = 0,
) -> None:
    """仅释放当前 owner，并记录取消/失败而不推进成功时间槽。"""

    # error_code 存在时按错误退避，否则按取消处理；底层仍会校验 token，避免旧 owner 覆盖新诊断。
    await _finish_job(
        claim,
        complete=False,
        counts=counts or PassCounts(),
        outcome="error" if error_code else "cancelled",
        duration_ms=duration_ms,
        error_code=error_code,
        retry_seconds=retry_seconds,
    )
