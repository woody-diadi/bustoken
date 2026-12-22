"""Real MySQL request ownership prevents stale and quota sweep lock inversions."""

# Every scenario owns a full release schema and real quota reservations.
import asyncio

# 装配 timedelta 依赖，使 test_reservation_worker_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 pytest 依赖，使 test_reservation_worker_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import reservation_worker as worker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaReservation

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountWindowReservation, ProviderUsageCapReservation

# 复用真实实现 test.integration.test_gateway_recovery_mysql，避免在本模块复制其规则
from test.integration.test_gateway_recovery_mysql import NOW, gateway_case

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["stale", "quota"])
async def test_request_owner_does_not_deadlock_with_sweeper(kind, monkeypatch) -> None:
    """A writer owning R can finish A/Q while a competing recovery pass skips that request."""
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 request_owner_does_not_deadlock_with_sweeper 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 request_owner_does_not_deadlock_with_sweeper 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 request_owner_does_not_deadlock_with_sweeper 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Isolate a legal request/attempt/quota chain from old acceptance candidates.
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_request_owner_does_not_deadlock_with_sweeper 此阶段的边界操作
                await db.execute(
                    update(ProviderAttempt).values(heartbeat_at=(NOW + timedelta(days=2)).replace(tzinfo=None))
                )
                # 等待 db.execute 完成 test_request_owner_does_not_deadlock_with_sweeper 此阶段的边界操作
                await db.execute(
                    update(QuotaReservation).values(expires_at=(NOW + timedelta(days=2)).replace(tzinfo=None))
                )
            # 为 request_owner_does_not_deadlock_with_sweeper 准备 (_, request, attempt) 场景数据
            _, request, attempt = await gateway_case(sessions)
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 request_owner_does_not_deadlock_with_sweeper 准备 attempt_id 场景数据
                attempt_id = await db.scalar(
                    select(ProviderAttempt.id).where(
                        ProviderAttempt.enterprise_id == 1,
                        ProviderAttempt.request_id == request.request_id,
                        ProviderAttempt.attempt_no == attempt.attempt_no,
                    )
                )
            # 为 request_owner_does_not_deadlock_with_sweeper 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_request_owner_does_not_deadlock_with_sweeper 此阶段的边界操作
                await db.execute(
                    update(QuotaReservation)
                    .where(QuotaReservation.request_id == request.request_id)
                    .values(expires_at=now - timedelta(seconds=1))
                )
            # 将数据库操作限定在 sessions(), writer.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as writer, writer.begin():
                # This is the real R->A->Q writer order that formerly closed both deadlock cycles.
                await writer.execute(
                    select(GatewayRequest)
                    .where(GatewayRequest.enterprise_id == 1, GatewayRequest.request_id == request.request_id)
                    .with_for_update()
                )
                # 为 request_owner_does_not_deadlock_with_sweeper 准备 operation 场景数据
                operation = (
                    worker._recover_stale_gateway_attempts(now=now, limit=50)
                    if kind == "stale"
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else worker._expire_quota_reservations(now=now, limit=50)
                )
                # 保留 result 的实际执行结果，供 request_owner_does_not_deadlock_with_sweeper 核对行为
                result = await asyncio.wait_for(operation, timeout=5)
                # 核对 result、kind 满足 request_owner_does_not_deadlock_with_sweeper 的预期契约
                assert result == ({"prepared_cancelled": 0, "dispatch_unknown": 0} if kind == "stale" else 0)
                # 等待 writer.execute 完成 test_request_owner_does_not_deadlock_with_sweeper 此阶段的边界操作
                await writer.execute(select(ProviderAttempt).where(ProviderAttempt.id == attempt_id).with_for_update())
                # 等待 writer.execute 完成 test_request_owner_does_not_deadlock_with_sweeper 此阶段的边界操作
                await writer.execute(
                    select(QuotaReservation)
                    .where(QuotaReservation.request_id == request.request_id, QuotaReservation.enterprise_id == 1)
                    .with_for_update()
                )
            # Once free, stale dispatch becomes unknown and its quota remains reserved.
            if kind == "stale":
                # 核对 worker._recover_stale_gateway_attempts、now 满足 request_owner_does_not_deadlock_with_sweeper 的预期契约
                assert (await worker._recover_stale_gateway_attempts(now=now, limit=50))["dispatch_unknown"] == 1
            # 核对 worker._expire_quota_reservations、now 满足 request_owner_does_not_deadlock_with_sweeper 的预期契约
            assert await worker._expire_quota_reservations(now=now, limit=50) == 0
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 request_owner_does_not_deadlock_with_sweeper 准备 reservation 场景数据
                reservation = await db.scalar(
                    select(QuotaReservation).where(QuotaReservation.request_id == request.request_id)
                )
                # 核对 reservation.status 满足 request_owner_does_not_deadlock_with_sweeper 的预期契约
                assert reservation.status in {"active", "partially_settled"}
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_request_owner_does_not_deadlock_with_sweeper 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
async def test_stale_hint_rechecks_fresh_heartbeat_and_quota_conserves(monkeypatch) -> None:
    """A fresh writer wins after discovery; a later safe expiry releases its ledger once."""
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 此阶段的边界操作
                await db.execute(
                    update(ProviderAttempt).values(heartbeat_at=(NOW + timedelta(days=2)).replace(tzinfo=None))
                )
                # 等待 db.execute 完成 test_stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 此阶段的边界操作
                await db.execute(
                    update(QuotaReservation).values(expires_at=(NOW + timedelta(days=2)).replace(tzinfo=None))
                )
            # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 (_, request, attempt) 场景数据
            _, request, attempt = await gateway_case(sessions)
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 attempt_id 场景数据
                attempt_id = await db.scalar(
                    select(ProviderAttempt.id).where(
                        ProviderAttempt.enterprise_id == 1,
                        ProviderAttempt.request_id == request.request_id,
                        ProviderAttempt.attempt_no == attempt.attempt_no,
                    )
                )
            # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 original 场景数据
            original = worker.request_row
            # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 advanced 场景数据
            advanced = False

            # 定义异步函数 refresh_before_claim，接收 session
            async def refresh_before_claim(session, **kwargs):
                # 复用并允许修改外层函数的状态 advanced
                nonlocal advanced
                # Discovery has closed before the first claim; a normal heartbeat update must finish.
                if not advanced:
                    # 为 refresh_before_claim 准备 advanced 场景数据
                    advanced = True
                    # 将数据库操作限定在 sessions(), writer.begin() 的生命周期内，由上下文完成退出处理
                    async with sessions() as writer, writer.begin():
                        # 等待 writer.execute 完成 refresh_before_claim 此阶段的边界操作
                        await writer.execute(
                            update(ProviderAttempt).where(ProviderAttempt.id == attempt_id).values(heartbeat_at=now)
                        )
                # 将 original、session、kwargs 交还调用方，作为 refresh_before_claim 的处理结果
                return await original(session, **kwargs)

            # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(worker, "request_row", refresh_before_claim)
            # 核对 asyncio.wait_for、worker._recover_stale_gateway_attempts、now 满足 stale_hint_rechecks_fresh_heartbeat_and…
            assert await asyncio.wait_for(worker._recover_stale_gateway_attempts(now=now, limit=50), timeout=5) == {
                "prepared_cancelled": 0,
                "dispatch_unknown": 0,
            }
            # 核对 advanced 满足 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 的预期契约
            assert advanced
            # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(worker, "request_row", original)
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # Confirmed no-consumption allows the existing release ledger, unlike unknown dispatch.
                await db.execute(
                    update(ProviderAttempt)
                    .where(ProviderAttempt.id == attempt_id)
                    .values(status="cancelled", may_have_consumed=False, terminal_at=now)
                )
                # 等待 db.execute 完成 test_stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 此阶段的边界操作
                await db.execute(
                    update(QuotaReservation)
                    .where(QuotaReservation.request_id == request.request_id)
                    .values(expires_at=now - timedelta(seconds=1))
                )
            # Set both supply expiries on the same now-safe request, retaining their financial quantities.
            async with sessions() as db, db.begin():
                # 逐轮处理 AccountWindowReservation、ProviderUsageCapReservation，使 test_stale_hint_rechecks_fresh_heartbeat_…
                for model in (AccountWindowReservation, ProviderUsageCapReservation):
                    # 等待 db.execute 完成 test_stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 此阶段的边界操作
                    await db.execute(update(model).where(model.request_id == request.request_id).values(expires_at=now))
            # 核对 worker._expire_window_reservations、now 满足 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 的预期契约
            assert await worker._expire_window_reservations(now=now, limit=50) >= 1
            # 核对 worker._expire_provider_cap_reservations、now 满足 stale_hint_rechecks_fresh_heartbeat_and_quota_conserve…
            assert await worker._expire_provider_cap_reservations(now=now, limit=50) >= 1
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 cap 场景数据
                cap = await db.scalar(
                    select(ProviderUsageCapReservation).where(
                        ProviderUsageCapReservation.request_id == request.request_id
                    )
                )
                # 核对 cap.status、cap.released_quota_eq、cap.authorized_quota_eq 满足 stale_hint_rechecks_fresh_heartbeat_an…
                assert cap.status == "released" and cap.released_quota_eq == cap.authorized_quota_eq
            # 核对 worker._expire_quota_reservations、now 满足 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 的预期契约
            assert await worker._expire_quota_reservations(now=now, limit=50) == 1
            # 核对 worker._expire_quota_reservations、now 满足 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 的预期契约
            assert await worker._expire_quota_reservations(now=now, limit=50) == 0
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 准备 row 场景数据
                row = await db.scalar(select(QuotaReservation).where(QuotaReservation.request_id == request.request_id))
                # 核对 row.status 满足 stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 的预期契约
                assert row.status == "expired"
                # 核对 row.authorized_quota_eq、row.settled_quota_eq、row.released_unused… 满足 stale_hint_rechecks_fresh_hea…
                assert row.authorized_quota_eq == row.settled_quota_eq + row.released_unused_quota_eq
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_stale_hint_rechecks_fresh_heartbeat_and_quota_conserves 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("empty", [False, True])
async def test_quota_attempt_keys_do_not_lock_next_request_gap(empty) -> None:
    """Both empty and final request prefixes allow an unrelated legal attempt insert."""

    # 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
    from app.domains.governance.repository import SqlAlchemyGovernanceRepository

    # 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
    from test.integration.test_statement_settlement_mysql import clone

    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 quota_attempt_keys_do_not_lock_next_request_gap 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 quota_attempt_keys_do_not_lock_next_request_gap 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 为 quota_attempt_keys_do_not_lock_next_request_gap 准备 request 场景数据
                request = await db.get(GatewayRequest, 7001)
                # 为 quota_attempt_keys_do_not_lock_next_request_gap 准备 attempt 场景数据
                attempt = await db.get(ProviderAttempt, 7002)
                # 逐轮处理 此处限定的输入，使 test_quota_attempt_keys_do_not_lock_next_request_gap 按声明的范围推进
                for identity in ("zzzz-owner", "zzzz-owner-next"):
                    # 通过 db.add 维护 test_quota_attempt_keys_do_not_lock_next_request_gap 的阶段集合，使后续成员处理基于最新状态
                    db.add(clone(request, request_id=identity, client_idempotency_key=identity))
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 依据 empty 区分处理路径，保证 test_quota_attempt_keys_do_not_lock_next_request_gap 只执行适用分支
                if not empty:
                    # 通过 db.add 维护 test_quota_attempt_keys_do_not_lock_next_request_gap 的阶段集合，使后续成员处理基于最新状态
                    db.add(clone(attempt, request_id="zzzz-owner", upstream_idempotency_key="zzzz-owner"))
                # 为 quota_attempt_keys_do_not_lock_next_request_gap 准备 fresh 场景数据
                fresh = clone(attempt, request_id="zzzz-owner-next", upstream_idempotency_key="zzzz-owner-next")
            # 将数据库操作限定在 sessions(), owner.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as owner, owner.begin():
                # Match the production guard before its first plain key read, without any isolation override.
                await worker.request_row(owner, enterprise_id=1, request_id="zzzz-owner")
                # 等待 SqlAlchemyGovernanceRepository(…).account 完成 test_quota_attempt_keys_do_not_lock_next_request_gap …
                await SqlAlchemyGovernanceRepository(owner).account(1, 4005, lock=True)
                # 等待 worker._has_unresolved_quota_liability 完成 test_quota_attempt_keys_do_not_lock_next_request_gap 此阶段…
                await worker._has_unresolved_quota_liability(
                    owner, worker._Candidate(0, 1, "zzzz-owner", quota_account_id=4005)
                )

                # 定义异步函数 insert，封装此处处理步骤
                async def insert():
                    # FK-valid parent already exists; only the new attempt is inserted concurrently.
                    async with sessions() as writer, writer.begin():
                        # 通过 writer.add 维护 insert 的阶段集合，使后续成员处理基于最新状态
                        writer.add(fresh)
                        # 调用 writer.flush 执行其约定操作
                        await writer.flush()

                # 等待 asyncio.wait_for 完成 test_quota_attempt_keys_do_not_lock_next_request_gap 此阶段的边界操作
                await asyncio.wait_for(insert(), 5)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_quota_attempt_keys_do_not_lock_next_request_gap 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
async def test_quota_account_guard_skips_direct_ledger_quota_owner(monkeypatch) -> None:
    """Public ledger Q->Account cannot cycle with worker Account->Q because Q is skipped."""

    # 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
    from app.domains.governance.ledger import QuotaLedgerService

    # 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
    from app.domains.governance.repository import SqlAlchemyGovernanceRepository

    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 (_, request, _) 场景数据
            _, request, _ = await gateway_case(sessions)
            # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_quota_account_guard_skips_direct_ledger_quota_owner 此阶段的边界操作
                await db.execute(
                    update(ProviderAttempt)
                    .where(ProviderAttempt.request_id == request.request_id)
                    .values(status="cancelled", may_have_consumed=False, terminal_at=now)
                )
                # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 row 场景数据
                row = await db.scalar(select(QuotaReservation).where(QuotaReservation.request_id == request.request_id))
                # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 candidate 场景数据
                candidate = worker._Candidate(row.id, 1, request.request_id, quota_account_id=row.quota_account_id)
            # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 (account_held, ledger_waiting) 场景数据
            account_held, ledger_waiting = asyncio.Event(), asyncio.Event()
            # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 original_liability 场景数据
            original_liability = worker._has_unresolved_quota_liability
            # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 original_account 场景数据
            original_account = SqlAlchemyGovernanceRepository.account
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as ledger_db:

                # 定义异步函数 liability，接收 session, hint
                async def liability(session, hint):
                    # The worker owns Account here; wait until the direct ledger attempts the same account.
                    account_held.set()
                    # 等待 asyncio.wait_for 完成 liability 此阶段的边界操作
                    await asyncio.wait_for(ledger_waiting.wait(), 5)
                    # 将 original_liability、session、hint 交还调用方，作为 liability 的处理结果
                    return await original_liability(session, hint)

                # 定义异步函数 account，接收 repository
                async def account(repository, *args, **kwargs):
                    # 依据 repository.session、ledger_db 区分处理路径，保证 account 只执行适用分支
                    if repository.session is ledger_db:
                        # 调用 ledger_waiting.set 完成 account 此阶段的边界操作
                        ledger_waiting.set()
                    # 将 original_account、repository、args、kwargs 交还调用方，作为 account 的处理结果
                    return await original_account(repository, *args, **kwargs)

                # 为 quota_account_guard_skips_direct_ledger_quota_owner 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(worker, "_has_unresolved_quota_liability", liability)
                # 为 quota_account_guard_skips_direct_ledger_quota_owner 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(SqlAlchemyGovernanceRepository, "account", account)
                # 将数据库操作限定在 ledger_db.begin() 的生命周期内，由上下文完成退出处理
                async with ledger_db.begin():
                    # 等待 ledger_db.execute 完成 test_quota_account_guard_skips_direct_ledger_quota_owner 此阶段的边界操作
                    await ledger_db.execute(
                        select(QuotaReservation).where(QuotaReservation.id == candidate.id).with_for_update()
                    )

                    # 定义异步函数 sweep，封装此处处理步骤
                    async def sweep():
                        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
                        async with sessions() as db, db.begin():
                            # 将 worker._expire_one_reservation、db、QuotaReservation、ca… 交还调用方，作为 sweep 的处理结果
                            return await worker._expire_one_reservation(db, QuotaReservation, candidate, now=now)

                    # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 scanner 场景数据
                    scanner = asyncio.create_task(sweep())
                    # 等待 asyncio.wait_for 完成 test_quota_account_guard_skips_direct_ledger_quota_owner 此阶段的边界操作
                    await asyncio.wait_for(account_held.wait(), 5)
                    # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 release 场景数据
                    release = asyncio.create_task(
                        QuotaLedgerService(SqlAlchemyGovernanceRepository(ledger_db)).release_reservation(
                            enterprise_id=1,
                            reservation_id=candidate.id,
                            reason="reservation_expired",
                            expired=True,
                            occurred_at=now,
                        )
                    )
                    # Worker sees locked Q and releases Account; the original public ledger then commits normally.
                    assert await asyncio.wait_for(scanner, 5) is False
                    # 等待 asyncio.wait_for 完成 test_quota_account_guard_skips_direct_ledger_quota_owner 此阶段的边界操作
                    await asyncio.wait_for(release, 5)
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 quota_account_guard_skips_direct_ledger_quota_owner 准备 row 场景数据
                row = await db.get(QuotaReservation, candidate.id)
                # 核对 row.status、row.remaining_reserved_quota_eq 满足 quota_account_guard_skips_direct_ledger_quota_owner …
                assert row.status == "expired" and row.remaining_reserved_quota_eq == 0
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_quota_account_guard_skips_direct_ledger_quota_owner 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
async def test_new_attempt_after_expiry_discovery_preserves_liability(monkeypatch) -> None:
    """A newly committed unresolved attempt is included by the guarded key read."""

    # 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
    from test.integration.test_statement_settlement_mysql import clone

    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 new_attempt_after_expiry_discovery_preserves_liability 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 new_attempt_after_expiry_discovery_preserves_liability 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 new_attempt_after_expiry_discovery_preserves_liability 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 为 new_attempt_after_expiry_discovery_preserves_liability 准备 (_, request, _) 场景数据
            _, request, _ = await gateway_case(sessions)
            # 为 new_attempt_after_expiry_discovery_preserves_liability 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_new_attempt_after_expiry_discovery_preserves_liability 此阶段的边界操作
                await db.execute(update(QuotaReservation).values(expires_at=now + timedelta(days=1)))
                # 等待 db.execute 完成 test_new_attempt_after_expiry_discovery_preserves_liability 此阶段的边界操作
                await db.execute(
                    update(QuotaReservation)
                    .where(QuotaReservation.request_id == request.request_id)
                    .values(expires_at=now)
                )
                # 等待 db.execute 完成 test_new_attempt_after_expiry_discovery_preserves_liability 此阶段的边界操作
                await db.execute(
                    update(ProviderAttempt)
                    .where(ProviderAttempt.request_id == request.request_id)
                    .values(status="cancelled", may_have_consumed=False, terminal_at=now)
                )
            # 为 new_attempt_after_expiry_discovery_preserves_liability 准备 original 场景数据
            original = worker._reservation_candidates

            # 定义异步函数 discover，封装此处处理步骤
            async def discover(*args, **kwargs):
                # 为 discover 准备 hints 场景数据
                hints = await original(*args, **kwargs)
                # 将数据库操作限定在 sessions(), writer.begin() 的生命周期内，由上下文完成退出处理
                async with sessions() as writer, writer.begin():
                    # Real producers acquire R before adding another attempt under the same request.
                    await worker.request_row(writer, enterprise_id=1, request_id=request.request_id)
                    # 为 discover 准备 first 场景数据
                    first = await writer.scalar(
                        select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id)
                    )
                    # 通过 writer.add 维护 discover 的阶段集合，使后续成员处理基于最新状态
                    writer.add(
                        clone(
                            first,
                            attempt_no=2,
                            upstream_idempotency_key=request.request_id + "-new",
                            status="dispatching",
                            may_have_consumed=True,
                            terminal_at=None,
                        )
                    )
                # 将 hints 交还调用方，作为 discover 的处理结果
                return hints

            # 为 new_attempt_after_expiry_discovery_preserves_liability 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(worker, "_reservation_candidates", discover)
            # 核对 worker._expire_quota_reservations、now 满足 new_attempt_after_expiry_discovery_preserves_liability 的预期契约
            assert await worker._expire_quota_reservations(now=now, limit=50) == 0
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 new_attempt_after_expiry_discovery_preserves_liability 准备 row 场景数据
                row = await db.scalar(select(QuotaReservation).where(QuotaReservation.request_id == request.request_id))
                # 核对 row.status、row.remaining_reserved_quota_eq 满足 new_attempt_after_expiry_discovery_preserves_liabili…
                assert row.status == "active" and row.remaining_reserved_quota_eq > 0
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_new_attempt_after_expiry_discovery_preserves_liability 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
async def test_account_wait_precedes_first_rr_view_and_cycle_liability_sum(monkeypatch) -> None:
    """Another reservation releases while worker waits; closed-cycle SUM sees that commit."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import func

    # 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
    from app.domains.governance.ledger import QuotaLedgerService

    # 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
    from app.domains.governance.models import QuotaBalanceProjection, QuotaCycle

    # 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
    from app.domains.governance.repository import SqlAlchemyGovernanceRepository

    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 (_, first, _) 场景数据
            _, first, _ = await gateway_case(sessions)
            # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 (_, second, _) 场景数据
            _, second, _ = await gateway_case(sessions)
            # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_account_wait_precedes_first_rr_view_and_cycle_liability_sum 此阶段的边界操作
                await db.execute(
                    update(ProviderAttempt)
                    .where(ProviderAttempt.request_id.in_([first.request_id, second.request_id]))
                    .values(status="cancelled", may_have_consumed=False, terminal_at=now)
                )
                # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
                rows = (
                    await db.scalars(
                        select(QuotaReservation).where(
                            QuotaReservation.request_id.in_([first.request_id, second.request_id])
                        )
                    )
                ).all()
                # 按此处筛选与映射规则准备 by_request，限定后续处理的数据范围
                by_request = {row.request_id: row for row in rows}
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 (target, other) 场景数据
                target, other = by_request[first.request_id], by_request[second.request_id]
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 candidate 场景数据
                candidate = worker._Candidate(target.id, 1, first.request_id, quota_account_id=target.quota_account_id)
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 (other_id, account_id, cycle_id) 场景数据
                other_id, account_id, cycle_id = other.id, target.quota_account_id, target.quota_cycle_id
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 total_release 场景数据
                total_release = sum(row.remaining_reserved_quota_eq for row in rows)
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 cycle 场景数据
                cycle = await db.get(QuotaCycle, cycle_id)
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 cycle.status 场景数据
                cycle.status = "closed_with_pending_liability"
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 previous_released 场景数据
                previous_released = cycle.released_after_close_quota_eq
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 projection 场景数据
                projection = await db.scalar(
                    select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == account_id)
                )
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 previous_reserved 场景数据
                previous_reserved = projection.reserved_quota_eq
            # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 waiting 场景数据
            waiting = asyncio.Event()
            # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 original_account 场景数据
            original_account = SqlAlchemyGovernanceRepository.account
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as owner:

                # 定义异步函数 account，接收 repository
                async def account(repository, *args, **kwargs):
                    # No worker ordinary SELECT is allowed before this account wait completes.
                    if repository.session is not owner:
                        # 调用 waiting.set 完成 account 此阶段的边界操作
                        waiting.set()
                    # 将 original_account、repository、args、kwargs 交还调用方，作为 account 的处理结果
                    return await original_account(repository, *args, **kwargs)

                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 替换此处依赖，使测试输入和外部副作用可控
                monkeypatch.setattr(SqlAlchemyGovernanceRepository, "account", account)
                # 将数据库操作限定在 owner.begin() 的生命周期内，由上下文完成退出处理
                async with owner.begin():
                    # 等待 SqlAlchemyGovernanceRepository(…).account 完成 test_account_wait_precedes_first_rr_view_and_cycl…
                    await SqlAlchemyGovernanceRepository(owner).account(1, account_id, lock=True)

                    # 定义异步函数 sweep，封装此处处理步骤
                    async def sweep():
                        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
                        async with sessions() as db, db.begin():
                            # 将 worker._expire_one_reservation、db、QuotaReservation、ca… 交还调用方，作为 sweep 的处理结果
                            return await worker._expire_one_reservation(db, QuotaReservation, candidate, now=now)

                    # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 scanner 场景数据
                    scanner = asyncio.create_task(sweep())
                    # 等待 asyncio.wait_for 完成 test_account_wait_precedes_first_rr_view_and_cycle_liability_sum 此阶段的边界操作
                    await asyncio.wait_for(waiting.wait(), 5)
                    # This commit occurs after candidate discovery and before worker obtains its Account guard.
                    await QuotaLedgerService(SqlAlchemyGovernanceRepository(owner)).release_reservation(
                        enterprise_id=1,
                        reservation_id=other_id,
                        reason="reservation_expired",
                        expired=True,
                        occurred_at=now,
                    )
                # 核对 asyncio.wait_for、scanner 满足 account_wait_precedes_first_rr_view_and_cycle_liability_sum 的预期契约
                assert await asyncio.wait_for(scanner, 10) is True
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 cycle 场景数据
                cycle = await db.get(QuotaCycle, cycle_id)
                # 保留 actual 的实际执行结果，供 account_wait_precedes_first_rr_view_and_cycle_liability_sum 核对行为
                actual = await db.scalar(
                    select(func.coalesce(func.sum(QuotaReservation.remaining_reserved_quota_eq), 0)).where(
                        QuotaReservation.quota_cycle_id == cycle_id,
                        QuotaReservation.status.in_({"active", "partially_settled"}),
                    )
                )
                # 为 account_wait_precedes_first_rr_view_and_cycle_liability_sum 准备 projection 场景数据
                projection = await db.scalar(
                    select(QuotaBalanceProjection).where(QuotaBalanceProjection.quota_account_id == account_id)
                )
                # 核对 cycle.reservation_liability_quota_eq、actual 满足 account_wait_precedes_first_rr_view_and_cycle_liabi…
                assert cycle.reservation_liability_quota_eq == actual
                # 核对 total_release、cycle.released_after_close_quota_eq、previous_relea… 满足 account_wait_precedes_first_r…
                assert cycle.released_after_close_quota_eq - previous_released == total_release
                # 核对 total_release、previous_reserved、projection.reserved_quota_eq 满足 account_wait_precedes_first_rr_vie…
                assert previous_reserved - projection.reserved_quota_eq == total_release
                # 核对 projection.available_quota_eq、projection.reserved_quota_eq、proje… 满足 account_wait_precedes_first_r…
                assert (
                    projection.available_quota_eq
                    == projection.credited_quota_eq - projection.debited_quota_eq - projection.reserved_quota_eq
                )
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_account_wait_precedes_first_rr_view_and_cycle_liability_sum 结束后继续占用该资源
            await engine.dispose()


# 定义异步函数 _stale_resource_insert_case，接收 schema, model
async def _stale_resource_insert_case(schema: str, model) -> None:

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import event

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.ext.asyncio import AsyncSession

    # 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
    from test.integration.test_statement_settlement_mysql import clone

    # 为 _stale_resource_insert_case 准备 engine 场景数据
    engine = _account_engine(schema)
    # 为 _stale_resource_insert_case 准备 statements 场景数据
    statements = []

    # 定义函数 capture，接收 connection, cursor, sql, parameters, context, many
    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def capture(connection, cursor, sql, parameters, context, many):
        # 依据 sql.startswith、model.__tablename__ 区分处理路径，保证 capture 只执行适用分支
        if sql.startswith("UPDATE " + model.__tablename__ + " "):
            # 通过 statements.append 维护 capture 的阶段集合，使后续成员处理基于最新状态
            statements.append((sql, parameters))

    # 为 _stale_resource_insert_case 准备 (entered, release) 场景数据
    entered, release = asyncio.Event(), asyncio.Event()
    # 为 _stale_resource_insert_case 准备 armed 场景数据
    armed = False

    # 定义 Barrier，集中描述该类型的数据与行为
    class Barrier(AsyncSession):
        # 定义异步函数 execute，接收 self, statement
        async def execute(self, statement, *args, **kwargs):
            # 保留 result 的实际执行结果，供 execute 核对行为
            result = await super().execute(statement, *args, **kwargs)
            # 依据 armed、getattr、statement、statement.table.name、model.__tablename__ 区分处理路径，保证 execute 只执行适用分支
            if (
                armed
                and getattr(statement, "is_update", False)
                and statement.table.name == model.__tablename__
                and not entered.is_set()
            ):
                # 调用 entered.set 完成 execute 此阶段的边界操作
                entered.set()
                # 等待 release.wait 完成 execute 此阶段的边界操作
                await release.wait()
            # 将 result 交还调用方，作为 execute 的处理结果
            return result

    # 为 _stale_resource_insert_case 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, class_=Barrier, expire_on_commit=False)
    # 为 _stale_resource_insert_case 准备 original_factory 场景数据
    original_factory = worker.async_session
    # 为 _stale_resource_insert_case 准备 worker.async_session 场景数据
    worker.async_session = sessions
    # 为 _stale_resource_insert_case 准备 tasks 场景数据
    tasks = []
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
        async with sessions() as db, db.begin():
            # 等待 db.execute 完成 _stale_resource_insert_case 此阶段的边界操作
            await db.execute(
                update(ProviderAttempt).values(heartbeat_at=(NOW + timedelta(days=2)).replace(tzinfo=None))
            )
        # 为 _stale_resource_insert_case 准备 (_, request, _) 场景数据
        _, request, _ = await gateway_case(sessions)
        # 为 _stale_resource_insert_case 准备 now 场景数据
        now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
        # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
        async with sessions() as db, db.begin():
            # 为 _stale_resource_insert_case 准备 source_request 场景数据
            source_request = await db.scalar(
                select(GatewayRequest).where(GatewayRequest.request_id == request.request_id)
            )
            # 为 _stale_resource_insert_case 准备 attempt 场景数据
            attempt = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
            # 为 _stale_resource_insert_case 准备 attempt.status 场景数据
            attempt.status = "prepared"
            # 为 _stale_resource_insert_case 准备 attempt.may_have_consumed 场景数据
            attempt.may_have_consumed = False
            # 为 _stale_resource_insert_case 准备 fresh_id 场景数据
            fresh_id = "zzzz-fresh-" + model.__tablename__
            # 通过 db.add 维护 _stale_resource_insert_case 的阶段集合，使后续成员处理基于最新状态
            db.add(clone(source_request, request_id=fresh_id, client_idempotency_key=fresh_id))
            # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
            await db.flush()
            # 通过 db.add 维护 _stale_resource_insert_case 的阶段集合，使后续成员处理基于最新状态
            db.add(
                clone(
                    attempt,
                    request_id=fresh_id,
                    upstream_idempotency_key=fresh_id,
                    heartbeat_at=now + timedelta(days=2),
                )
            )
            # 为 _stale_resource_insert_case 准备 original 场景数据
            original = await db.scalar(select(model).where(model.request_id == request.request_id))
            # 为 _stale_resource_insert_case 准备 fresh 场景数据
            fresh = clone(original, request_id=fresh_id)
            # 依据 model、QuotaReservation 区分处理路径，保证 _stale_resource_insert_case 只执行适用分支
            if model is QuotaReservation:
                # Request-wide quota expiry must retain later reservation attempts, as the old predicate did.
                db.add(clone(original, attempt_no=2))
        # 为 _stale_resource_insert_case 准备 armed 场景数据
        armed = True
        # 为 _stale_resource_insert_case 准备 scanner 场景数据
        scanner = asyncio.create_task(worker._recover_stale_gateway_attempts(now=now, limit=50))
        # 通过 tasks.append 维护 _stale_resource_insert_case 的阶段集合，使后续成员处理基于最新状态
        tasks.append(scanner)
        # 等待 asyncio.wait_for 完成 _stale_resource_insert_case 此阶段的边界操作
        await asyncio.wait_for(entered.wait(), 10)

        # 定义异步函数 insert，封装此处处理步骤
        async def insert():
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 通过 db.add 维护 insert 的阶段集合，使后续成员处理基于最新状态
                db.add(fresh)
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()

        # 为 _stale_resource_insert_case 准备 writer 场景数据
        writer = asyncio.create_task(insert())
        # 通过 tasks.append 维护 _stale_resource_insert_case 的阶段集合，使后续成员处理基于最新状态
        tasks.append(writer)
        # Completion while scanner retains all request/resource locks disproves the former range gap.
        await asyncio.wait_for(writer, 5)
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as observer:
            # 为 _stale_resource_insert_case 准备 connection 场景数据
            connection = await observer.connection()
            # 为 _stale_resource_insert_case 准备 (sql, parameters) 场景数据
            sql, parameters = statements[-1]
            # 按查询约定提取 plans，让后续逻辑区分空结果和实际记录
            plans = (await connection.exec_driver_sql("EXPLAIN " + sql, parameters)).mappings().all()
            # 核对 plans、all、plan 满足 _stale_resource_insert_case 的预期契约
            assert plans and all(plan["key"] == "PRIMARY" for plan in plans)
            # 核对 sql 满足 _stale_resource_insert_case 的预期契约
            assert "id" in sql and "status" in sql
        # 调用 release.set 完成 _stale_resource_insert_case 此阶段的边界操作
        release.set()
        # 核对 asyncio.wait_for、scanner 满足 _stale_resource_insert_case 的预期契约
        assert (await asyncio.wait_for(scanner, 10))["prepared_cancelled"] == 1
        # 等待 asyncio.wait_for 完成 _stale_resource_insert_case 此阶段的边界操作
        await asyncio.wait_for(writer, 10)
        # 依据 model、QuotaReservation 区分处理路径，保证 _stale_resource_insert_case 只执行适用分支
        if model is QuotaReservation:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as observer:
                # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
                rows = (
                    await observer.scalars(
                        select(QuotaReservation).where(QuotaReservation.request_id == request.request_id)
                    )
                ).all()
                # 核对 row.attempt_no、rows 满足 _stale_resource_insert_case 的预期契约
                assert {row.attempt_no for row in rows} == {1, 2}
                # 核对 all、row.expires_at、now、rows 满足 _stale_resource_insert_case 的预期契约
                assert all(row.expires_at == now for row in rows)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 _stale_resource_insert_case 此阶段的边界操作
        release.set()
        # 逐轮处理 tasks，使 _stale_resource_insert_case 按声明的范围推进
        for task in tasks:
            # 依据 task.done 区分处理路径，保证 _stale_resource_insert_case 只执行适用分支
            if not task.done():
                # 调用 task.cancel 完成 _stale_resource_insert_case 此阶段的边界操作
                task.cancel()
        # 依据 tasks 区分处理路径，保证 _stale_resource_insert_case 只执行适用分支
        if tasks:
            # 等待 asyncio.gather 完成 _stale_resource_insert_case 此阶段的边界操作
            await asyncio.gather(*tasks, return_exceptions=True)
        # 为 _stale_resource_insert_case 准备 worker.async_session 场景数据
        worker.async_session = original_factory
        # 完成 engine.dispose 的资源收尾，避免 _stale_resource_insert_case 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("model", [QuotaReservation, AccountWindowReservation, ProviderUsageCapReservation])
async def test_stale_prepared_updates_do_not_lock_new_request_resource_gap(model) -> None:
    """All three prepared-resource updates retain PK plans and permit fresh request inserts."""
    # Full FK/check fixtures prove the inserts are legal identities, not reduced-schema approximations.
    with temporary_acceptance_schema() as schema:
        # 等待 _stale_resource_insert_case 完成 test_stale_prepared_updates_do_not_lock_new_request_resource_gap 此阶段的边界操作
        await _stale_resource_insert_case(schema, model)
