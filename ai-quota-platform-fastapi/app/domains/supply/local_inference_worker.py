"""Background processing for queued local-inference model discovery.

本地推理模型发现的后台消费逻辑。

从队列中领取 status=queued 的同步任务，标记 running 后逐个执行模型同步，
并写入审计日志。使用 SKIP LOCKED 避免多 worker 抢同一任务。
"""

# 模块说明：实现 local_inference_worker 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 local_inference_worker 使用标准接口完成其职责
import asyncio

# 装配 timedelta 依赖，使 local_inference_worker 使用标准接口完成其职责
from datetime import timedelta

# 绑定当前领取参数，避免循环闭包与类型推断歧义。
from functools import partial

# 装配 logging 依赖，使 local_inference_worker 使用标准接口完成其职责
import logging

# 装配 Any, cast 依赖，使 local_inference_worker 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 local_inference_worker 使用标准接口完成其职责
from uuid import uuid4

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, literal_column, or_, select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import CursorResult

# 复用共享边界 app.background.item_logging，避免在本模块复制其规则
from app.background.item_logging import item_scope, log_item_result

# 复用共享边界 app.background.results，避免在本模块复制其规则
from app.background.results import record_pass_counts

# 复用共享边界 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import async_session

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用共享边界 app.domains.platform.services.audit_service，避免在本模块复制其规则
from app.domains.platform.services.audit_service import AuditService

# 复用共享边界 app.domains.supply.local_inference_runtime，避免在本模块复制其规则
from app.domains.supply.local_inference_runtime import LOCAL_PROVIDER_TYPES

# 复用共享边界 app.domains.supply.local_inference_service，避免在本模块复制其规则
from app.domains.supply.local_inference_service import lock_model_sync_claim, probe_account, process_model_sync

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import LocalInferenceModelSync, Provider, ProviderAccount

# 复用共享边界 app.utils.task_lease，避免在本模块复制其规则
from app.utils.task_lease import LeaseLostError, run_with_lease

# 复用共享边界 app.utils.time_utils，避免在本模块复制其规则
from app.utils.time_utils import utc_naive_now as _now


# 调用 getLogger 获取 logger，供后续业务分支继续处理。
logger = logging.getLogger("app.scheduled_tasks.local_inference")


# 业务意图：原子领取排队任务，或回收已过期的 running 任务。
async def _claim_model_sync_tasks(*, limit: int = 1) -> list[tuple[int, str]]:
    """原子领取排队任务，或回收已过期的 running 任务。"""
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # queued 任务立即可领取；当前 running 契约必须持有租约，仅租约过期时回收。
        rows = list(
            (
                await session.execute(
                    select(LocalInferenceModelSync)
                    .where(
                        or_(
                            LocalInferenceModelSync.status == "queued",
                            (LocalInferenceModelSync.status == "running")
                            & (LocalInferenceModelSync.claim_expires_at <= now),
                        )
                    )
                    .order_by(LocalInferenceModelSync.created_at, LocalInferenceModelSync.id)
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        # 准备 claims，作为当前流程的中间状态或输出数据。
        claims = []
        # 为每行生成新的 fencing token，并把任务推进到 running 后提交领取结果。
        for row in rows:
            # 准备 token，作为当前流程的中间状态或输出数据。
            token = uuid4().hex
            # 准备 row.status，作为当前流程的中间状态或输出数据。
            row.status = "running"
            # 准备 row.started_at，作为当前流程的中间状态或输出数据。
            row.started_at = now
            # 准备 row.claim_token，作为当前流程的中间状态或输出数据。
            row.claim_token = token
            # 准备 row.claim_expires_at，作为当前流程的中间状态或输出数据。
            row.claim_expires_at = now + timedelta(seconds=settings.LOCAL_INFERENCE_MODEL_SYNC_LEASE_SECONDS)
            # 准备 row.version，作为当前流程的中间状态或输出数据。
            row.version += 1
            # 调用 append 完成当前阶段的外部交互或状态处理。
            claims.append((row.id, token))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return claims


# 业务意图：在远程发现期间续租仍由当前 token 持有的模型同步任务。
async def _renew_model_sync_claim(task_id: int, token: str) -> bool:
    """在远程发现期间续租仍由当前 token 持有的模型同步任务。"""
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 更新条件同时校验任务状态、token 和未过期时间，防止旧 owner 复活租约。
        result = await session.execute(
            update(LocalInferenceModelSync)
            .where(
                LocalInferenceModelSync.id == task_id,
                LocalInferenceModelSync.status == "running",
                LocalInferenceModelSync.claim_token == token,
                LocalInferenceModelSync.claim_expires_at > now,
            )
            .values(claim_expires_at=now + timedelta(seconds=settings.LOCAL_INFERENCE_MODEL_SYNC_LEASE_SECONDS))
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bool(cast(CursorResult, result).rowcount == 1)


# 业务意图：在同一事务内完成带 fencing 的同步结果与审计写入。
async def _process_model_sync_claim(task_id: int, token: str) -> str:
    """在同一事务内完成带 fencing 的同步结果与审计写入。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 get 获取 task，供后续业务分支继续处理。
        task = await session.get(LocalInferenceModelSync, task_id)
        # 任务已被删除时无法继续校验 claim，直接以租约丢失结束。
        if task is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LeaseLostError("local model sync task no longer exists")
        # service 内部会在写模型和最终状态前再次校验 token，避免过期 worker 写入。
        task = await process_model_sync(session, task, commit_result=False, claim_token=token)
        # 调用 log 完成当前阶段的外部交互或状态处理。
        await AuditService.log(
            session,
            user_id=task.requested_by_user_id,
            enterprise_id=task.enterprise_id,
            action=f"local_inference.model_sync.{task.status}",
            target_type="local_inference_model_sync",
            target_id=task.id,
            detail={"discovered": task.discovered_count, "missing": task.missing_count, "failed": task.failed_count},
            is_privileged=True,
        )
        # 准备 status，作为当前流程的中间状态或输出数据。
        status = task.status
        # 调用 list 获取 failure_items，供后续业务分支继续处理。
        failure_items = list((task.result_summary or {}).get("failures", []))
        # 准备 task_enterprise_id，作为当前流程的中间状态或输出数据。
        task_enterprise_id = task.enterprise_id
        # 业务状态、审计意图和 claim 清理一起提交，确保完成状态不会缺少审计。
        await session.commit()
        # 遍历 failure_items，逐项执行当前集合的处理逻辑。
        for failure in failure_items:
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="local_model_sync_account",
                identifiers={
                    "task_id": task_id,
                    "enterprise_id": task_enterprise_id,
                    "account_id": failure["account_id"],
                },
                reason_code=failure["error_code"],
            )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return status


# 业务意图：仅在当前 worker 仍持有任务 claim 时记录失败。
async def _fail_model_sync_claim(task_id: int, token: str, error: Exception) -> None:
    """仅在当前 worker 仍持有任务 claim 时记录失败。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 lock_model_sync_claim 获取 current，供后续业务分支继续处理。
        current = await lock_model_sync_claim(session, task_id, token)
        # lock_model_sync_claim 找不到有效 owner 时会抛 LeaseLostError，调用方不会覆盖新 owner。
        current.status = "failed"
        # 调用 _now 获取 current.finished_at，供后续业务分支继续处理。
        current.finished_at = _now()
        # 调用 max 获取 current.failed_count，供后续业务分支继续处理。
        current.failed_count = max(1, current.failed_count)
        # 调用 getattr 获取 current.error_code，供后续业务分支继续处理。
        current.error_code = getattr(error, "code", "LOCAL_MODEL_SYNC_FAILED")
        # 准备 current.safe_message，作为当前流程的中间状态或输出数据。
        current.safe_message = "模型同步失败"
        # 准备 current.claim_token，作为当前流程的中间状态或输出数据。
        current.claim_token = None
        # 准备 current.claim_expires_at，作为当前流程的中间状态或输出数据。
        current.claim_expires_at = None
        # 准备 current.version，作为当前流程的中间状态或输出数据。
        current.version += 1
        # 调用 log 完成当前阶段的外部交互或状态处理。
        await AuditService.log(
            session,
            user_id=current.requested_by_user_id,
            enterprise_id=current.enterprise_id,
            action="local_inference.model_sync.failed",
            target_type="local_inference_model_sync",
            target_id=current.id,
            detail={"error_code": current.error_code},
            is_privileged=True,
        )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()


# 业务意图：按批次即时领取、在 I/O 期间续租，并回收已过期的同步任务。
async def run_local_inference_model_sync_pass(*, limit: int | None = None) -> dict[str, int]:
    """按批次即时领取、在 I/O 期间续租，并回收已过期的同步任务。"""
    # 准备 counts，作为当前流程的中间状态或输出数据。
    counts = {"claimed": 0, "completed": 0, "failed": 0}
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(claimed=0)
    # 每轮最多处理配置批量或调用方指定数量，避免单次后台 pass 无界运行。
    for _ in range(settings.LOCAL_INFERENCE_MODEL_SYNC_BATCH_SIZE if limit is None else limit):
        # 调用 _claim_model_sync_tasks 获取 claims，供后续业务分支继续处理。
        claims = await _claim_model_sync_tasks()
        # 没有可领取任务时结束当前 pass，不再继续空轮询。
        if not claims:
            # 根据当前条件调整循环控制流。
            break
        # 准备 (task_id, token)，作为当前流程的中间状态或输出数据。
        task_id, token = claims[0]
        # 准备 counts['claimed']，作为当前流程的中间状态或输出数据。
        counts["claimed"] += 1
        # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
        record_pass_counts(claimed=1)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with item_scope("local_model_sync", {"task_id": task_id}):
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 回调绑定本轮任务与令牌；远程发现期间续租不会读到下一轮领取结果。
                status = await run_with_lease(
                    partial(_process_model_sync_claim, task_id, token),
                    renew=partial(_renew_model_sync_claim, task_id, token),
                    interval=settings.LOCAL_INFERENCE_MODEL_SYNC_LEASE_SECONDS / 3,
                )
                # 准备 counts['completed']，作为当前流程的中间状态或输出数据。
                counts["completed"] += 1
                # 根据 status != 'completed' 选择对应业务分支。
                if status != "completed":
                    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                    log_item_result(
                        "partial" if status == "partial" else "failed",
                        entity="local_model_sync",
                        identifiers={"task_id": task_id},
                        reason_code="model_sync_" + status,
                    )
                # partial 仍算任务执行完成，但按 succeeded/failed 维度分别记录实际结果。
                record_pass_counts(
                    succeeded=int(status == "completed"),
                    failed=int(status != "completed"),
                    details={"partial_tasks": int(status == "partial")},
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except LeaseLostError:
                # 任务所有权丢失时跳过结果写入，等待新的 owner 继续处理。
                record_pass_counts(skipped=1)
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "skipped",
                    entity="local_model_sync",
                    identifiers={"task_id": task_id},
                    reason_code="lease_lost",
                )
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except Exception as exc:
                # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
                try:
                    # 普通异常先尝试以当前 token 写入失败终态；若期间易主则只计 skipped。
                    await _fail_model_sync_claim(task_id, token, exc)
                # 捕获当前阶段的失败并按统一错误语义向上层传递。
                except LeaseLostError:
                    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                    record_pass_counts(skipped=1)
                    # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                    log_item_result(
                        "skipped",
                        entity="local_model_sync",
                        identifiers={"task_id": task_id},
                        reason_code="lease_lost_during_failure_recording",
                        error=exc,
                    )
                    # 根据当前条件调整循环控制流。
                    continue
                # 准备 counts['failed']，作为当前流程的中间状态或输出数据。
                counts["failed"] += 1
                # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
                record_pass_counts(failed=1)
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="local_model_sync",
                    identifiers={"task_id": task_id},
                    error=exc,
                )
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return counts


# 业务意图：领取一批可立即执行的本地账户健康探测任务。
async def _claim_local_probes(excluded: set[int]) -> list[tuple[int, str]]:
    """领取一批可立即执行的本地账户健康探测任务。"""
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 all 获取 rows，供后续业务分支继续处理。
        rows = (
            (
                await session.execute(
                    select(ProviderAccount)
                    .join(Provider, Provider.id == ProviderAccount.provider_id)
                    .outerjoin(Enterprise, Enterprise.id == ProviderAccount.enterprise_id)
                    .where(
                        Provider.provider_type.in_(LOCAL_PROVIDER_TYPES),
                        Provider.status == "active",
                        Provider.probe_enabled.is_(True),
                        ProviderAccount.manual_status == "enabled",
                        ProviderAccount.id.not_in(excluded),
                        or_(ProviderAccount.enterprise_id.is_(None), Enterprise.is_active.is_(True)),
                        or_(
                            ProviderAccount.last_probe_at.is_(None),
                            func.timestampdiff(literal_column("MINUTE"), ProviderAccount.last_probe_at, now)
                            >= Provider.probe_recovery_minutes,
                        ),
                        or_(
                            ProviderAccount.probe_claim_expires_at.is_(None),
                            ProviderAccount.probe_claim_expires_at <= now,
                        ),
                    )
                    .order_by(ProviderAccount.id)
                    .limit(
                        min(
                            settings.LOCAL_INFERENCE_HEALTH_CONCURRENCY,
                            settings.LOCAL_INFERENCE_HEALTH_BATCH_SIZE - len(excluded),
                        )
                    )
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        # 准备 claims，作为当前流程的中间状态或输出数据。
        claims = []
        # 为每个账户写入探测 claim，限制同一批大小和并发量。
        for row in rows:
            # 准备 token，作为当前流程的中间状态或输出数据。
            token = uuid4().hex
            # 准备 row.probe_claim_token，作为当前流程的中间状态或输出数据。
            row.probe_claim_token = token
            # 准备 row.probe_claim_expires_at，作为当前流程的中间状态或输出数据。
            row.probe_claim_expires_at = now + timedelta(seconds=settings.LOCAL_INFERENCE_PROBE_LEASE_SECONDS)
            # 调用 append 完成当前阶段的外部交互或状态处理。
            claims.append((row.id, token))
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await session.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return claims


# 业务意图：延长仍有效的探测租约，不复活已经过期的 owner。
async def _renew_probe_claim(account_id: int, token: str) -> bool:
    """延长仍有效的探测租约，不复活已经过期的 owner。"""
    # 调用 _now 获取 now，供后续业务分支继续处理。
    now = _now()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 只有 token 匹配且旧租约仍未过期时才允许续期。
        result = await session.execute(
            update(ProviderAccount)
            .where(
                ProviderAccount.id == account_id,
                ProviderAccount.probe_claim_token == token,
                ProviderAccount.probe_claim_expires_at > now,
            )
            .values(probe_claim_expires_at=now + timedelta(seconds=settings.LOCAL_INFERENCE_PROBE_LEASE_SECONDS))
        )
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return bool(cast(CursorResult, result).rowcount == 1)


# 业务意图：探测一个已领取账户，并由 service 用 owner 条件栅栏式回写结果。
async def _run_probe_claim(account_id: int, token: str) -> dict[str, Any]:
    """探测一个已领取账户，并由 service 用 owner 条件栅栏式回写结果。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session:
        # 调用 scalar 获取 account，供后续业务分支继续处理。
        account = await session.scalar(
            select(ProviderAccount).where(
                ProviderAccount.id == account_id,
                ProviderAccount.probe_claim_token == token,
                ProviderAccount.manual_status == "enabled",
            )
        )
        # 查询不到仍归当前 token 持有且启用的账户时，阻止旧 worker 发起网络请求。
        if account is None:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise LeaseLostError("local probe account is no longer owned")
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return await probe_account(session, account, claim_token=token)


# 业务意图：按原子 owner 比较释放失败探测的 claim。
async def _clear_probe_claim(account_id: int, token: str) -> None:
    """按原子 owner 比较释放失败探测的 claim。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with async_session() as session, session.begin():
        # 仅清理 token 相同的 claim，避免擦除其他 worker 新领取的租约。
        await session.execute(
            update(ProviderAccount)
            .where(
                ProviderAccount.id == account_id,
                ProviderAccount.probe_claim_token == token,
            )
            .values(probe_claim_token=None, probe_claim_expires_at=None)
        )


# 业务意图：执行有界健康探测批次，续租活动任务并隔离旧 owner。
async def run_local_inference_health_pass() -> int:
    """执行有界健康探测批次，续租活动任务并隔离旧 owner。"""
    # 调用 set 获取 seen，供后续业务分支继续处理。
    seen: set[int] = set()
    # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
    record_pass_counts(claimed=0)

    # 业务意图：执行单个探测 claim，并把成功、失败或失主结果计入 pass 统计。
    async def execute(account_id: int, token: str) -> None:
        """执行单个探测 claim，并把成功、失败或失主结果计入 pass 统计。"""
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 调用 run_with_lease 获取 result，供后续业务分支继续处理。
            result = await run_with_lease(
                lambda: _run_probe_claim(account_id, token),
                renew=lambda: _renew_probe_claim(account_id, token),
                interval=settings.LOCAL_INFERENCE_PROBE_LEASE_SECONDS / 3,
            )
            # healthy 才计入 succeeded，其余协议/认证/网络结果统一归入 failed。
            record_pass_counts(succeeded=int(result["status"] == "healthy"), failed=int(result["status"] != "healthy"))
            # 根据 result['status'] != 'healthy' 选择对应业务分支。
            if result["status"] != "healthy":
                # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
                log_item_result(
                    "failed",
                    entity="local_health_probe",
                    identifiers={"account_id": account_id},
                    reason_code=result.get("diagnostic_code") or result["status"],
                )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except LeaseLostError:
            # 任务已被其他 worker 接管时不清理其 claim，只记录跳过。
            record_pass_counts(skipped=1)
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "skipped",
                entity="local_health_probe",
                identifiers={"account_id": account_id},
                reason_code="lease_lost",
            )
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception as exc:
            # 未分类异常释放当前 token 的 claim，防止失败任务长期阻塞后续探测。
            record_pass_counts(failed=1)
            # 调用 log_item_result 完成当前阶段的外部交互或状态处理。
            log_item_result(
                "failed",
                entity="local_health_probe",
                identifiers={"account_id": account_id},
                error=exc,
            )
            # 调用 _clear_probe_claim 完成当前阶段的外部交互或状态处理。
            await _clear_probe_claim(account_id, token)

    # 循环直到达到本 pass 上限；没有可领取账户时提前结束。
    while len(seen) < settings.LOCAL_INFERENCE_HEALTH_BATCH_SIZE:
        # 调用 _claim_local_probes 获取 claims，供后续业务分支继续处理。
        claims = await _claim_local_probes(seen)
        # 根据 not claims 选择对应业务分支。
        if not claims:
            # 根据当前条件调整循环控制流。
            break
        # 调用 update 完成当前阶段的外部交互或状态处理。
        seen.update(account_id for account_id, _ in claims)
        # 调用 record_pass_counts 完成当前阶段的外部交互或状态处理。
        record_pass_counts(claimed=len(claims))
        # 同一批账户并行探测，TaskGroup 负责等待所有子任务完成。
        async with asyncio.TaskGroup() as group:
            # 遍历 claims，逐项执行当前集合的处理逻辑。
            for account_id, token in claims:
                # 调用 create_task 完成当前阶段的外部交互或状态处理。
                group.create_task(execute(account_id, token))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return len(seen)


# 业务意图：周期性运行本地推理健康探测，保持节点可见性。
async def local_inference_health_loop() -> None:
    """周期性运行本地推理健康探测，保持节点可见性。"""
    # 持续处理当前状态，直到业务退出条件成立。
    while True:
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 每轮执行一个有界 pass；单轮异常只记录日志，不终止长期后台循环。
            await run_local_inference_health_pass()
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except asyncio.CancelledError:
            # 取消是应用停机信号，重新抛出以便上层正确结束任务。
            raise
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except Exception:
            # 其他异常隔离在本轮，随后仍按配置间隔继续下一轮。
            logger.warning("local inference health pass failed")
        # 无论本轮成功或失败，都等待固定间隔再启动下一轮。
        await asyncio.sleep(settings.LOCAL_INFERENCE_HEALTH_INTERVAL_SECONDS)


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["local_inference_health_loop", "run_local_inference_health_pass", "run_local_inference_model_sync_pass"]
