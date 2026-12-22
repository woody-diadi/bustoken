"""T15/T16: SIGKILL real gateway/consumer processes at MySQL commit barriers.

Only the fixture-owned random schema is selected. Children get its name and a
request identity, never command-line credentials or an application database.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
import asyncio

# 装配 timedelta 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Decimal 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 multiprocessing 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
import multiprocessing

# 装配 Connection 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
from multiprocessing.connection import Connection

# 装配 os 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
import os

# 装配 signal 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
import signal

# 装配 traceback 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
import traceback

# 装配 Any 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_gateway_settlement_process_kill_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.gateway_fakes，避免在本模块复制其规则
from app.domains.accounting.gateway_fakes import FakeUpstream

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import (
    SqlAlchemyGatewayLifecycle,
    attempt_state_from_model,
    request_state_from_model,
)

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayRecoveryWorker, RecoveryDisposition, RecoveryEvidence

# 复用真实实现 app.domains.accounting.gateway_settlement，避免在本模块复制其规则
from app.domains.accounting.gateway_settlement import GatewaySettlementWorker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, OutboxEvent, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation, QuotaTransaction

# 复用真实实现 app.domains.reservation_worker，避免在本模块复制其规则
from app.domains.reservation_worker import _Candidate, _expire_one_reservation

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapProjection, ProviderUsageCapReservation

# 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

# 复用真实实现 test.integration.test_gateway_settlement_mysql，避免在本模块复制其规则
from test.integration.test_gateway_settlement_mysql import evidence

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 gateway_settlement_process_kill_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.skipif(os.name != "posix", reason="requires real SIGKILL")]


# 定义异步函数 _barrier，接收 connection, stage
async def _barrier(connection: Connection, stage: str) -> None:
    # 调用 connection.send 完成 _barrier 此阶段的边界操作
    connection.send({"barrier": stage, "pid": os.getpid()})
    # Parent SIGKILL is the only completion: no Python cancellation, rollback mock or finally block.
    await asyncio.Future()


# 定义异步函数 _child_work，接收 schema, request_id, action, connection
async def _child_work(schema: str, request_id: str, action: str, connection: Connection) -> None:
    # 核对 schema.startswith 满足 _child_work 的预期契约
    assert schema.startswith("tokenplatform_sql_review_"), "child requires the owned acceptance schema"
    # 为 _child_work 准备 engine 场景数据
    engine = _account_engine(schema)
    # 为 _child_work 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 _child_work 准备 lifecycle 场景数据
    lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=None, defer_settlement=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 依据 action 区分处理路径，保证 _child_work 只执行适用分支
        if action in {"evidence_before_commit", "evidence_after_commit"}:
            # 为 _child_work 准备 lifecycle.defer_settlement 场景数据
            lifecycle.defer_settlement = True
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 _child_work 准备 request_row 场景数据
                request_row = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request_id))
                # 为 _child_work 准备 attempt_row 场景数据
                attempt_row = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request_id))
                # 为 _child_work 准备 quota 场景数据
                quota = await db.get(QuotaReservation, attempt_row.quota_reservation_id)
                # 为 _child_work 准备 request 场景数据
                request = request_state_from_model(request_row, quota)
                # 为 _child_work 准备 attempt 场景数据
                attempt = attempt_state_from_model(attempt_row, protocol=request_row.client_type)
            # 依据 action 区分处理路径，保证 _child_work 只执行适用分支
            if action == "evidence_before_commit":
                # 为 _child_work 准备 original 场景数据
                original = lifecycle._handoff_terminal

                # 定义异步函数 before_commit，封装此处处理步骤
                async def before_commit(*args: Any, **kwargs: Any) -> None:
                    # 等待 original 完成 before_commit 此阶段的边界操作
                    await original(*args, **kwargs)
                    # Flush evidence, task metadata and both retained liabilities into the still-open
                    # transaction, then die before its context manager can issue COMMIT.
                    await args[0].flush()
                    # 等待 _barrier 完成 before_commit 此阶段的边界操作
                    await _barrier(connection, action)

                # 为 _child_work 准备 lifecycle._handoff_terminal 场景数据
                lifecycle._handoff_terminal = before_commit
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:

                # 定义异步函数 after_commit，封装此处处理步骤
                async def after_commit(*args: Any, **kwargs: Any) -> None:
                    # This method is called only after persist_attempt_evidence's transaction exited.
                    await _barrier(connection, action)

                # 为 _child_work 准备 lifecycle.release_execution_resources 场景数据
                lifecycle.release_execution_resources = after_commit
            # 等待 lifecycle.persist_attempt_evidence 完成 _child_work 此阶段的边界操作
            await lifecycle.persist_attempt_evidence(request, attempt, evidence(), at=NOW + timedelta(seconds=1))
            # 终止 _child_work 此条失败路径，将异常交给调用方决定后续处理
            raise AssertionError("expected SIGKILL barrier was not reached")

        # 为 _child_work 准备 worker 场景数据
        worker = GatewaySettlementWorker(lifecycle)
        # 依据 action 区分处理路径，保证 _child_work 只执行适用分支
        if action == "claim_after_commit":
            # 为 _child_work 准备 claims 场景数据
            claims = await worker.claim(now=NOW + timedelta(seconds=2), limit=1)
            # 核对 claims[索引].request.request_id、request_id、len、claims 满足 _child_work 的预期契约
            assert len(claims) == 1 and claims[0].request.request_id == request_id
            # 等待 _barrier 完成 _child_work 此阶段的边界操作
            await _barrier(connection, action)
        # 依据 action 区分处理路径，保证 _child_work 只执行适用分支
        elif action == "supply_before_commit":

            # 定义异步函数 before_supply_commit，封装此处处理步骤
            async def before_supply_commit(*args: Any, **kwargs: Any) -> None:
                # account_usage already COMMITted; settle_supply has changed cap/window rows but
                # has not committed them or marked the task completed. Force SQL writes before kill.
                await args[0].flush()
                # 等待 _barrier 完成 before_supply_commit 此阶段的边界操作
                await _barrier(connection, action)

            # 为 _child_work 准备 lifecycle._release_lease 场景数据
            lifecycle._release_lease = before_supply_commit
            # 等待 worker.run_once 完成 _child_work 此阶段的边界操作
            await worker.run_once(now=NOW + timedelta(seconds=2), limit=1)
            # 终止 _child_work 此条失败路径，将异常交给调用方决定后续处理
            raise AssertionError("expected SIGKILL barrier was not reached")
        # 依据 action 区分处理路径，保证 _child_work 只执行适用分支
        elif action == "recover_uncommitted":
            # 为 _child_work 准备 upstream 场景数据
            upstream = FakeUpstream()
            # 保留 upstream.recovery_result 的实际执行结果，供 _child_work 核对行为
            upstream.recovery_result = RecoveryEvidence(RecoveryDisposition.USAGE_CONFIRMED, evidence=evidence())
            # 保留 result 的实际执行结果，供 _child_work 核对行为
            result = await GatewayRecoveryWorker(lifecycle, upstream).run_once(
                stale_before=NOW + timedelta(minutes=2), now=NOW + timedelta(minutes=3)
            )
            # 调用 connection.send 完成 _child_work 此阶段的边界操作
            connection.send({"done": result, "pid": os.getpid()})
        # 依据 action 区分处理路径，保证 _child_work 只执行适用分支
        elif action == "restart_consumer":
            # A fresh process has neither the old session nor its in-memory ownership. The old
            # durable lease is expired at this test clock, so only a new fencing generation can write.
            result = await worker.run_once(now=NOW + timedelta(minutes=3))
            # 调用 connection.send 完成 _child_work 此阶段的边界操作
            connection.send({"done": result, "pid": os.getpid()})
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 终止 _child_work 此条失败路径，将异常交给调用方决定后续处理
            raise AssertionError("unsupported child action")
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 _child_work 结束后继续占用该资源
        await engine.dispose()


# 定义函数 _child_entry，接收 schema, request_id, action, connection
def _child_entry(schema: str, request_id: str, action: str, connection: Connection) -> None:
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 asyncio.run 完成 _child_entry 此阶段的边界操作
        asyncio.run(_child_work(schema, request_id, action, connection))
    # 捕获此处列出的异常，按该分支的规则处理失败
    except BaseException as error:
        # Do not emit exception values or SQL parameters; enough safe metadata remains to locate a failure.
        connection.send(
            {
                "error": type(error).__name__,
                "frames": [
                    (frame.filename, frame.lineno, frame.name) for frame in traceback.extract_tb(error.__traceback__)
                ],
            }
        )
        # 终止 _child_entry 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 connection.close 的资源收尾，避免 _child_entry 结束后继续占用该资源
        connection.close()


# 定义异步函数 _process，接收 schema, request_id, action, kill
async def _process(schema: str, request_id: str, action: str, *, kill: bool) -> dict[str, Any]:
    # 为 _process 准备 context 场景数据
    context = multiprocessing.get_context("spawn")
    # 为 _process 准备 (parent, child) 场景数据
    parent, child = context.Pipe(duplex=False)
    # 为 _process 准备 process 场景数据
    process = context.Process(target=_child_entry, args=(schema, request_id, action, child))
    # 调用 process.start 完成 _process 此阶段的边界操作
    process.start()
    # 完成 child.close 的资源收尾，避免 _process 结束后继续占用该资源
    child.close()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 核对 asyncio.to_thread、parent.poll 满足 _process 的预期契约
        assert await asyncio.to_thread(parent.poll, 30), f"child did not reach {action} barrier"
        # 为 _process 准备 message 场景数据
        message = parent.recv()
        # 核对 message 满足 _process 的预期契约
        assert "error" not in message, message
        # 核对 process.pid、message、os.getpid 满足 _process 的预期契约
        assert message["pid"] == process.pid and process.pid != os.getpid()
        # 依据 kill 区分处理路径，保证 _process 只执行适用分支
        if kill:
            # 核对 action、message 满足 _process 的预期契约
            assert message["barrier"] == action
            # Kill only the exact child created above. SIGKILL bypasses rollback/finally handlers.
            process.kill()
            # 等待 asyncio.to_thread 完成 _process 此阶段的边界操作
            await asyncio.to_thread(process.join, 10)
            # 核对 process.exitcode、signal.SIGKILL 满足 _process 的预期契约
            assert process.exitcode == -signal.SIGKILL
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 message 满足 _process 的预期契约
            assert "done" in message
            # 等待 asyncio.to_thread 完成 _process 此阶段的边界操作
            await asyncio.to_thread(process.join, 10)
            # 核对 process.exitcode 满足 _process 的预期契约
            assert process.exitcode == 0
        # 将 message 交还调用方，作为 _process 的处理结果
        return message
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 依据 process.is_alive 区分处理路径，保证 _process 只执行适用分支
        if process.is_alive():
            # 完成 process.kill 的资源收尾，避免 _process 结束后继续占用该资源
            process.kill()
            # 等待 asyncio.to_thread 完成 _process 此阶段的边界操作
            await asyncio.to_thread(process.join, 10)
        # 完成 parent.close 的资源收尾，避免 _process 结束后继续占用该资源
        parent.close()
        # 完成 process.close 的资源收尾，避免 _process 结束后继续占用该资源
        process.close()


# 定义异步函数 _snapshot，接收 sessions, request_id
async def _snapshot(sessions: Any, request_id: str) -> dict[str, Any]:
    # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
    async with sessions() as db:
        # 为 _snapshot 准备 request 场景数据
        request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request_id))
        # 为 _snapshot 准备 attempt 场景数据
        attempt = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request_id))
        # 为 _snapshot 准备 quota 场景数据
        quota = await db.get(QuotaReservation, attempt.quota_reservation_id)
        # 为 _snapshot 准备 cap 场景数据
        cap = await db.scalar(
            select(ProviderUsageCapReservation).where(ProviderUsageCapReservation.request_id == request_id)
        )
        # 为 _snapshot 准备 window 场景数据
        window = await db.scalar(
            select(AccountWindowReservation).where(AccountWindowReservation.request_id == request_id)
        )
        # 为 _snapshot 准备 projection 场景数据
        projection = await db.scalar(
            select(ProviderUsageCapProjection).where(
                ProviderUsageCapProjection.enterprise_id == cap.enterprise_id,
                ProviderUsageCapProjection.access_key_id == cap.access_key_id,
                ProviderUsageCapProjection.quota_cycle_id == cap.quota_cycle_id,
                ProviderUsageCapProjection.provider_id == cap.provider_id,
            )
        )
        # 为 _snapshot 准备 usages 场景数据
        usages = int(
            await db.scalar(select(func.count()).select_from(UsageRecord).where(UsageRecord.request_id == request_id))
        )
        # 为 _snapshot 准备 debits 场景数据
        debits = int(
            await db.scalar(
                select(func.count()).select_from(QuotaTransaction).where(QuotaTransaction.request_id == request_id)
            )
        )
        # 为 _snapshot 准备 fact 场景数据
        fact = await db.scalar(select(UsageRecord).where(UsageRecord.request_id == request_id))
        # 为 _snapshot 准备 outbox 场景数据
        outbox = (
            int(
                await db.scalar(
                    select(func.count()).select_from(OutboxEvent).where(OutboxEvent.aggregate_id == str(fact.id))
                )
            )
            if fact
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else 0
        )
        # 将 request、attempt、quota、cap、window 交还调用方，作为 _snapshot 的处理结果
        return {
            "request": request,
            "attempt": attempt,
            "quota": quota,
            "cap": cap,
            "window": window,
            "projection": projection,
            "usages": usages,
            "debits": debits,
            "outbox": outbox,
            "amount": Decimal(fact.quota_eq_amount) if fact else None,
        }


# 验证 sigkill_gateway_and_consumer_then_new_process_converges_once 场景，使用独立测试输入和断言
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stage",
    [
        "evidence_before_commit",
        "evidence_after_commit",
        "claim_after_commit",
        "supply_before_commit",
    ],
)
async def test_sigkill_gateway_and_consumer_then_new_process_converges_once(settlement_schema: str, stage: str) -> None:
    # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 engine 场景数据
    engine = _account_engine(settlement_schema)
    # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 (lifecycle, request, attempt) 场景数据
        lifecycle, request, attempt = await gateway_case(sessions)
        # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 initial 场景数据
        initial = await _snapshot(sessions, request.request_id)
        # 依据 stage 区分处理路径，保证 test_sigkill_gateway_and_consumer_then_new_process_converges_once 只执行适用分支
        if stage in {"claim_after_commit", "supply_before_commit"}:
            # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 lifecycle.defer_settlement 场景数据
            lifecycle.defer_settlement = True
            # 等待 lifecycle.persist_attempt_evidence 完成 test_sigkill_gateway_and_consumer_then_new_process_converges_onc…
            await lifecycle.persist_attempt_evidence(request, attempt, evidence(), at=NOW + timedelta(seconds=1))
        # 等待 _process 完成 test_sigkill_gateway_and_consumer_then_new_process_converges_once 此阶段的边界操作
        await _process(settlement_schema, request.request_id, stage, kill=True)
        # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 interrupted 场景数据
        interrupted = await _snapshot(sessions, request.request_id)
        # 核对 interrupted[索引].status、interrupted 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
        assert interrupted["cap"].status == interrupted["window"].status == "reserved"
        # 依据 stage 区分处理路径，保证 test_sigkill_gateway_and_consumer_then_new_process_converges_once 只执行适用分支
        if stage == "evidence_before_commit":
            # Real MySQL discarded the killed process's uncommitted evidence, task and extra hold.
            assert interrupted["request"].status == "upstream_running"
            # 核对 interrupted[索引].status、interrupted 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期…
            assert interrupted["attempt"].status == "dispatching"
            # 核对 interrupted[索引].settlement_status、interrupted 满足 sigkill_gateway_and_consumer_then_new_process_converg…
            assert interrupted["attempt"].settlement_status is None
            # 核对 interrupted[索引].raw_usage_snapshot、interrupted 满足 sigkill_gateway_and_consumer_then_new_process_conver…
            assert interrupted["attempt"].raw_usage_snapshot is None
            # 核对 interrupted[索引].remaining_reserved_quota_eq、initial[索引].remainin… 满足 sigkill_gateway_and_consumer_then…
            assert interrupted["quota"].remaining_reserved_quota_eq == initial["quota"].remaining_reserved_quota_eq
            # 核对 interrupted 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
            assert interrupted["usages"] == interrupted["debits"] == 0
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 interrupted[索引].status、interrupted 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期…
            assert interrupted["request"].status == "accounting_pending"
            # 核对 interrupted[索引].raw_usage_snapshot、interrupted 满足 sigkill_gateway_and_consumer_then_new_process_conver…
            assert interrupted["attempt"].raw_usage_snapshot is not None
            # 核对 interrupted[索引].settlement_status、interrupted、stage 满足 sigkill_gateway_and_consumer_then_new_process_c…
            assert interrupted["attempt"].settlement_status == (
                "pending" if stage == "evidence_after_commit" else "processing"
            )
            # Expiry cannot release either durable financial liability while the owning process is dead.
            for model, held in (
                (QuotaReservation, interrupted["quota"]),
                (ProviderUsageCapReservation, interrupted["cap"]),
                (AccountWindowReservation, interrupted["window"]),
            ):
                # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 candidate 场景数据
                candidate = _Candidate(
                    held.id,
                    1,
                    request.request_id,
                    attempt_no=1,
                    quota_account_id=held.quota_account_id if model is QuotaReservation else None,
                )
                # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
                async with sessions() as db, db.begin():
                    # 核对 _expire_one_reservation、db、model、candidate、NOW 满足 sigkill_gateway_and_consumer_then_new_proces…
                    assert not await _expire_one_reservation(db, model, candidate, now=NOW + timedelta(days=10))
            # 依据 stage 区分处理路径，保证 test_sigkill_gateway_and_consumer_then_new_process_converges_once 只执行适用分支
            if stage == "supply_before_commit":
                # 核对 interrupted 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
                assert interrupted["usages"] == interrupted["debits"] == interrupted["outbox"] == 1
                # 核对 interrupted[索引].remaining_reserved_quota_eq、interrupted 满足 sigkill_gateway_and_consumer_then_new_p…
                assert interrupted["quota"].remaining_reserved_quota_eq == 0
                # 核对 interrupted[索引].settled_quota_eq、interrupted[索引].confirmed_quota… 满足 sigkill_gateway_and_consumer_…
                assert interrupted["cap"].settled_quota_eq == interrupted["window"].confirmed_quota_eq == 0
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 核对 interrupted 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
                assert interrupted["usages"] == interrupted["debits"] == 0
                # 核对 interrupted[索引].remaining_reserved_quota_eq、initial[索引].remainin… 满足 sigkill_gateway_and_consumer_…
                assert interrupted["quota"].remaining_reserved_quota_eq > initial["quota"].remaining_reserved_quota_eq
        # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 action 场景数据
        action = "recover_uncommitted" if stage == "evidence_before_commit" else "restart_consumer"
        # 保留 result 的实际执行结果，供 sigkill_gateway_and_consumer_then_new_process_converges_once 核对行为
        result = await _process(settlement_schema, request.request_id, action, kill=False)
        # 核对 result、stage 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
        assert result["done"]["recovered" if stage == "evidence_before_commit" else "succeeded"] == 1
        # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 completed 场景数据
        completed = await _snapshot(sessions, request.request_id)
        # 核对 completed[索引].status、completed[索引].settlement_status、completed 满足 sigkill_gateway_and_consumer_then_new_pr…
        assert completed["request"].status == "accounted" and completed["attempt"].settlement_status == "completed"
        # 核对 completed 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
        assert completed["usages"] == completed["debits"] == completed["outbox"] == 1
        # 核对 completed[索引].status、completed 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
        assert completed["cap"].status == completed["window"].status == "settled"
        # 核对 completed[索引].settled_quota_eq、completed[索引].confirmed_quota_eq、… 满足 sigkill_gateway_and_consumer_then_new…
        assert completed["cap"].settled_quota_eq == completed["window"].confirmed_quota_eq == completed["amount"]
        # 核对 completed[索引].settled_quota_eq、initial[索引].settled_quota_eq、comp… 满足 sigkill_gateway_and_consumer_then_new…
        assert completed["projection"].settled_quota_eq == initial["projection"].settled_quota_eq + completed["amount"]
        # 核对 completed[索引].inflight_quota_eq、initial[索引].inflight_quota_eq、in… 满足 sigkill_gateway_and_consumer_then_new…
        assert (
            completed["projection"].inflight_quota_eq
            == initial["projection"].inflight_quota_eq - initial["cap"].authorized_quota_eq
        )
        # Restart once more in another process: no duplicate debit, supply consumption or outbox.
        assert (await _process(settlement_schema, request.request_id, "restart_consumer", kill=False))["done"][
            "claimed"
        ] == 0
        # 为 sigkill_gateway_and_consumer_then_new_process_converges_once 准备 replayed 场景数据
        replayed = await _snapshot(sessions, request.request_id)
        # 核对 replayed 满足 sigkill_gateway_and_consumer_then_new_process_converges_once 的预期契约
        assert replayed["usages"] == replayed["debits"] == replayed["outbox"] == 1
        # 核对 replayed[索引].version、completed[索引].version、replayed、completed 满足 sigkill_gateway_and_consumer_then_new_pro…
        assert replayed["cap"].version == completed["cap"].version
        # 核对 replayed[索引].version、completed[索引].version、replayed、completed 满足 sigkill_gateway_and_consumer_then_new_pro…
        assert replayed["window"].version == completed["window"].version
        # 核对 replayed[索引].version、completed[索引].version、replayed、completed 满足 sigkill_gateway_and_consumer_then_new_pro…
        assert replayed["projection"].version == completed["projection"].version
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_sigkill_gateway_and_consumer_then_new_process_converges_once 结束后继续占用该资源
        await engine.dispose()
