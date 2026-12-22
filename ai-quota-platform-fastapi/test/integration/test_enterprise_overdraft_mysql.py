"""Real InnoDB CAS, admission serialization and cycle debt conservation."""

# 装配 asyncio 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
import asyncio

# 装配 replace 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid4 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
from uuid import uuid4

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import HTTPException

# 装配 pytest 依赖，使 test_enterprise_overdraft_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest

# 复用真实实现 app.domains.governance.contracts，避免在本模块复制其规则
from app.domains.governance.contracts import GovernanceError, QuotaTransactionEventCode, ReservationAuthorization

# 复用真实实现 app.domains.governance.ledger，避免在本模块复制其规则
from app.domains.governance.ledger import QuotaLedgerService, retain_pending_liability

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import QuotaAccount, QuotaBalanceProjection, QuotaCycle, QuotaReservation

# 复用真实实现 app.domains.governance.overdraft，避免在本模块复制其规则
from app.domains.governance.overdraft import (
    OverdraftPolicy,
    OverdraftPolicyWrite,
    OverdraftSettings,
    freeze_policy,
    load_policy,
)

# 复用真实实现 app.domains.governance.overdraft_api，避免在本模块复制其规则
from app.domains.governance.overdraft_api import get_overdraft_accounts, save_overdraft_policy

# 复用真实实现 app.domains.governance.repository，避免在本模块复制其规则
from app.domains.governance.repository import SqlAlchemyGovernanceRepository

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_provider_cap_gap_mysql，避免在本模块复制其规则
from test.integration.test_provider_cap_gap_mysql import cap_case, current_cycle

# 复用真实实现 test.integration.test_quota_cycle_close_mysql，避免在本模块复制其规则
from test.integration.test_quota_cycle_close_mysql import closing_sessions as closing_sessions

# 复用真实实现 test.integration.test_quota_cycle_close_mysql，避免在本模块复制其规则
from test.integration.test_quota_cycle_close_mysql import operate

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import clone

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 enterprise_overdraft_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


# 定义异步函数 fund_account，接收 db, account_id, amount, identity
async def fund_account(db, account_id, amount, identity):
    # 为 fund_account 准备 path 场景数据
    path = []
    # 为 fund_account 准备 account 场景数据
    account = await db.get(QuotaAccount, account_id)
    # 逐轮处理 account，使 fund_account 按声明的范围推进
    while account is not None:
        # 通过 path.append 维护 fund_account 的阶段集合，使后续成员处理基于最新状态
        path.append(account.id)
        # 为 fund_account 准备 account 场景数据
        account = (
            await db.get(QuotaAccount, account.parent_quota_account_id) if account.parent_quota_account_id else None
        )
    # 调用 path.reverse 完成 fund_account 此阶段的边界操作
    path.reverse()
    # 为 fund_account 准备 ledger 场景数据
    ledger = QuotaLedgerService(SqlAlchemyGovernanceRepository(db))
    # 逐轮处理 enumerate、path，使 fund_account 按声明的范围推进
    for index, target in enumerate(path):
        # 为 fund_account 准备 source 场景数据
        source = path[index - 1] if index else None
        # 等待 ledger.post_transaction 完成 fund_account 此阶段的边界操作
        await ledger.post_transaction(
            enterprise_id=1,
            transaction_type="period_credit" if source is None else "allocation",
            event_code=QuotaTransactionEventCode.QUOTA_CYCLE_CREDIT
            if source is None
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else QuotaTransactionEventCode.QUOTA_CYCLE_ALLOCATION,
            quota_eq_amount=amount,
            idempotency_key=f"{identity}:{target}",
            source_quota_account_id=source,
            target_quota_account_id=target,
        )


# 验证 concurrent_policy_cas_preserves_other_enterprise_config 场景，使用独立测试输入和断言
async def test_concurrent_policy_cas_preserves_other_enterprise_config(settlement_schema):
    # 为 concurrent_policy_cas_preserves_other_enterprise_config 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 concurrent_policy_cas_preserves_other_enterprise_config 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 concurrent_policy_cas_preserves_other_enterprise_config 准备 actor 场景数据
    actor = SimpleNamespace(id=1, role="admin", enterprise_id=1)
    # 为 concurrent_policy_cas_preserves_other_enterprise_config 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 concurrent_policy_cas_preserves_other_enterprise_config 准备 enterprise 场景数据
            enterprise = await db.get(Enterprise, 1)
            # 为 concurrent_policy_cas_preserves_other_enterprise_config 准备 enterprise.config 场景数据
            enterprise.config = {"account_health": {"version": 12}, "branding": {"name": "keep"}}

        # 定义异步函数 writer，接收 ratio
        async def writer(ratio):
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # Establish a stale RR snapshot and stale ORM row in both writers.
                await db.get(Enterprise, 1)
                # 等待 barrier.wait 完成 writer 此阶段的边界操作
                await barrier.wait()
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 等待 save_overdraft_policy 完成 writer 此阶段的边界操作
                    await save_overdraft_policy(
                        OverdraftPolicyWrite(expected_version=0, settings=OverdraftSettings(enabled=True, ratio=ratio)),
                        1,
                        db,
                        actor,
                    )
                    # 将 此分支约定的值 交还调用方，作为 writer 的处理结果
                    return "saved"
                # 捕获此处列出的异常，按该分支的规则处理失败
                except HTTPException as exc:
                    # 回滚事务，撤销尚未提交的数据库变更
                    await db.rollback()
                    # 将 exc.status_code 交还调用方，作为 writer 的处理结果
                    return exc.status_code

        # 核对 sorted、str、asyncio.wait_for、asyncio.gather、writer 满足 concurrent_policy_cas_preserves_other_enterprise_conf…
        assert sorted(await asyncio.wait_for(asyncio.gather(writer("0.1"), writer("0.2")), 15), key=str) == [
            409,
            "saved",
        ]
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 concurrent_policy_cas_preserves_other_enterprise_config 准备 enterprise 场景数据
            enterprise = await db.get(Enterprise, 1)
            # 核对 enterprise.config 满足 concurrent_policy_cas_preserves_other_enterprise_config 的预期契约
            assert enterprise.config["account_health"] == {"version": 12}
            # 核对 enterprise.config 满足 concurrent_policy_cas_preserves_other_enterprise_config 的预期契约
            assert enterprise.config["branding"] == {"name": "keep"}
            # 核对 enterprise.config 满足 concurrent_policy_cas_preserves_other_enterprise_config 的预期契约
            assert enterprise.config["overdraft"]["version"] == 1
        # A pre-existing RR view still sees the new committed policy on current read.
        async with sessions.begin() as stale:
            # 等待 stale.execute 完成 test_concurrent_policy_cas_preserves_other_enterprise_config 此阶段的边界操作
            await stale.execute(select(Enterprise.id))
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as writer_db:
                # 等待 save_overdraft_policy 完成 test_concurrent_policy_cas_preserves_other_enterprise_config 此阶段的边界操作
                await save_overdraft_policy(
                    OverdraftPolicyWrite(expected_version=1, settings=OverdraftSettings(enabled=False)),
                    1,
                    writer_db,
                    actor,
                )
            # 核对 Await.version、load_policy、stale 满足 concurrent_policy_cas_preserves_other_enterprise_config 的预期契约
            assert (await load_policy(stale, 1)).version == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_concurrent_policy_cas_preserves_other_enterprise_config 结束后继续占用该资源
        await engine.dispose()


# 验证 same_account_concurrent_requests_cannot_spend_headroom_twice 场景，使用独立测试输入和断言
async def test_same_account_concurrent_requests_cannot_spend_headroom_twice(settlement_schema):
    # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 command 场景数据
        command = await cap_case(sessions, live=True)
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 request 场景数据
            request = await db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == command.request_id))
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 account_id 场景数据
            account_id = request.quota_account_id
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 other_id 场景数据
            other_id = "overdraft-" + uuid4().hex
            # 通过 db.add 维护 test_same_account_concurrent_requests_cannot_spend_headroom_twice 的阶段集合，使后续成员处理基于最新状态
            db.add(clone(request, request_id=other_id, client_idempotency_key=other_id))
            # 等待 fund_account 完成 test_same_account_concurrent_requests_cannot_spend_headroom_twice 此阶段的边界操作
            await fund_account(db, account_id, "20", other_id)
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 cycle 场景数据
            cycle = await db.get(QuotaCycle, command.quota_cycle_id)
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 (cycle.status, cycle.credited_quota_eq)…
            cycle.status, cycle.credited_quota_eq = "active", Decimal("1000")
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 (cycle.period_start, cycle.period_end) …
            cycle.period_start, cycle.period_end = now - timedelta(days=1), now + timedelta(days=1)
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 frozen 场景数据
            frozen = freeze_policy(
                OverdraftPolicy(enabled=True, ratio="0.1", max_quota_eq="80", version=1), cycle, now=now
            )
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 template 场景数据
            template = await db.get(QuotaReservation, 7101)
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 auth 场景数据
            auth = ReservationAuthorization(
                enterprise_id=1,
                request_id=command.request_id,
                attempt_no=1,
                quota_account_id=account_id,
                access_key_id=command.access_key_id,
                estimated_quota_eq=Decimal("70"),
                pricing_rule_id=template.pricing_rule_id,
                pricing_rule_checksum=template.pricing_rule_checksum,
                provider_id=template.provider_id,
                provider_account_id=template.provider_account_id,
                provider_model_id=template.provider_model_id,
                requested_collection_id=template.requested_collection_id,
                service_tier=template.service_tier,
                estimate_snapshot={"overdraft": frozen},
                max_billable_attempts=1,
                expires_at=now + timedelta(minutes=10),
                quota_cycle_id=cycle.id,
            )
        # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 barrier 场景数据
        barrier = asyncio.Barrier(2)

        # 定义异步函数 reserve，接收 request_id
        async def reserve(request_id):
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 等待 db.execute 完成 reserve 此阶段的边界操作
                await db.execute(select(QuotaBalanceProjection.id))
                # 等待 barrier.wait 完成 reserve 此阶段的边界操作
                await barrier.wait()
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 为 reserve 准备 row 场景数据
                    row = await QuotaLedgerService(SqlAlchemyGovernanceRepository(db)).create_reservation(
                        replace(auth, request_id=request_id)
                    )
                    # 提交事务，使本次数据库变更生效
                    await db.commit()
                    # 将 row.id 交还调用方，作为 reserve 的处理结果
                    return row.id
                # 捕获此处列出的异常，按该分支的规则处理失败
                except GovernanceError as exc:
                    # 回滚事务，撤销尚未提交的数据库变更
                    await db.rollback()
                    # 将 exc.code 交还调用方，作为 reserve 的处理结果
                    return exc.code

        # 保留 results 的实际执行结果，供 same_account_concurrent_requests_cannot_spend_headroom_twice 核对行为
        results = await asyncio.wait_for(asyncio.gather(reserve(command.request_id), reserve(other_id)), 15)
        # 核对 results.count 满足 same_account_concurrent_requests_cannot_spend_headroom_twice 的预期契约
        assert results.count("quota_insufficient") == 1
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 为 same_account_concurrent_requests_cannot_spend_headroom_twice 准备 projection 场景数据
            projection = await SqlAlchemyGovernanceRepository(db).projection(1, account_id)
            # 核对 projection.available_quota_eq 满足 same_account_concurrent_requests_cannot_spend_headroom_twice 的预期契约
            assert projection.available_quota_eq == -50
            # 核对 projection.reserved_quota_eq 满足 same_account_concurrent_requests_cannot_spend_headroom_twice 的预期契约
            assert projection.reserved_quota_eq == 70
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_same_account_concurrent_requests_cannot_spend_headroom_twice 结束后继续占用该资源
        await engine.dispose()


# 验证 pending_actual_overrun_survives_cycle_close_and_new_credit 场景，使用独立测试输入和断言
async def test_pending_actual_overrun_survives_cycle_close_and_new_credit(closing_sessions):
    # 将数据库操作限定在 closing_sessions.begin() 的生命周期内，由上下文完成退出处理
    async with closing_sessions.begin() as db:
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 row 场景数据
        row = await db.get(QuotaReservation, 7101, with_for_update=True)
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 projection 场景数据
        projection = await db.get(QuotaBalanceProjection, 7801)
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 before_balance 场景数据
        before_balance = projection.credited_quota_eq - projection.debited_quota_eq
        # Freeze more than this cycle can pay; this is already incurred consumption.
        actual = row.settled_quota_eq + Decimal("100")
        # 等待 retain_pending_liability 完成 test_pending_actual_overrun_survives_cycle_close_and_new_credit 此阶段的边界操作
        await retain_pending_liability(db, row, actual, datetime.now(UTC))
        # 核对 projection.available_quota_eq、before_balance 满足 pending_actual_overrun_survives_cycle_close_and_new_credit…
        assert projection.available_quota_eq == before_balance - 100
    # 将数据库操作限定在 closing_sessions() 的生命周期内，由上下文完成退出处理
    async with closing_sessions() as db:
        # 等待 operate 完成 test_pending_actual_overrun_survives_cycle_close_and_new_credit 此阶段的边界操作
        await operate(db)
        # 提交事务，使本次数据库变更生效
        await db.commit()
    # 将数据库操作限定在 closing_sessions.begin() 的生命周期内，由上下文完成退出处理
    async with closing_sessions.begin() as db:
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 cycle 场景数据
        cycle = await db.get(QuotaCycle, 4201)
        # 核对 cycle.status 满足 pending_actual_overrun_survives_cycle_close_and_new_credit 的预期契约
        assert cycle.status == "closed_with_pending_liability"
        # 核对 cycle.reservation_liability_quota_eq 满足 pending_actual_overrun_survives_cycle_close_and_new_credit 的预期契约
        assert cycle.reservation_liability_quota_eq == 100
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 projection 场景数据
        projection = await db.get(QuotaBalanceProjection, 7801)
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 before 场景数据
        before = projection.available_quota_eq
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 ledger 场景数据
        ledger = QuotaLedgerService(SqlAlchemyGovernanceRepository(db))
        # 等待 fund_account 完成 test_pending_actual_overrun_survives_cycle_close_and_new_credit 此阶段的边界操作
        opened = clone(
            cycle,
            completed_at=None,
            credited_quota_eq=Decimal(0),
            expired_quota_eq=Decimal(0),
            reservation_liability_quota_eq=Decimal(0),
            released_after_close_quota_eq=Decimal(0),
            late_settled_quota_eq=Decimal(0),
        )
        current_cycle(opened)
        opened.started_at = opened.period_start
        db.add(opened)
        await db.flush()
        await fund_account(db, projection.quota_account_id, "20", "new-credit-with-old-pending")
        assert opened.credited_quota_eq == 20
        assert cycle.reservation_liability_quota_eq == 100
        # 核对 projection.available_quota_eq、before 满足 pending_actual_overrun_survives_cycle_close_and_new_credit 的预期契约
        assert projection.available_quota_eq == before + 20
        # 核对 projection.available_quota_eq 满足 pending_actual_overrun_survives_cycle_close_and_new_credit 的预期契约
        assert projection.available_quota_eq < 0
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 view 场景数据
        view = await get_overdraft_accounts(1, 0, 200, db, SimpleNamespace(role="admin", enterprise_id=1))
        # 为 pending_actual_overrun_survives_cycle_close_and_new_credit 准备 entry 场景数据
        entry = next(
            item for item in json.loads(view.body)["data"]["items"] if item["id"] == projection.quota_account_id
        )
        # 核对 Decimal、entry 满足 pending_actual_overrun_survives_cycle_close_and_new_credit 的预期契约
        assert Decimal(entry["pending_settlement_quota_eq"]) == 100
        # 核对 Decimal、entry 满足 pending_actual_overrun_survives_cycle_close_and_new_credit 的预期契约
        assert Decimal(entry["reserved_quota_eq"]) == 100
        # 核对 entry 满足 pending_actual_overrun_survives_cycle_close_and_new_credit 的预期契约
        assert entry["warning"] is True
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 pending_actual_overrun_survives_cycle_close_and_new_credit 通过
        with pytest.raises(GovernanceError, match="cannot be released"):
            # 等待 ledger.release_reservation 完成 test_pending_actual_overrun_survives_cycle_close_and_new_credit 此阶段的边界操作
            await ledger.release_reservation(enterprise_id=1, reservation_id=7101, reason="expiry", expired=True)


# 验证 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 场景，使用独立测试输入和断言
async def test_default_provider_cap_persists_frozen_headroom_and_enforces_reduction(settlement_schema):

    # 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
    from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

    # 复用真实实现 app.domains.supply.provider_caps，避免在本模块复制其规则
    from app.domains.supply.provider_caps import ProviderCapExceededError, ProviderCapReservationService

    # 为 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 准备 engine 场景数据
    engine = _engine(settlement_schema)
    # 为 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 准备 command 场景数据
        command = replace(
            await cap_case(sessions),
            policy=None,
            authorized_quota_eq=Decimal("25"),
            default_overdraft_quota_eq=Decimal("10"),
        )
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 准备 first 场景数据
            first = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)
            # 核对 first.candidate_exempt_quota_eq 满足 default_provider_cap_persists_frozen_headroom_and_enforces_reductio…
            assert first.candidate_exempt_quota_eq == 0, "Overdraft is not a reporting exemption"
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 准备 replay 场景数据
            replay = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(command)
            # 核对 replay.id、first.id 满足 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 的预期契约
            assert replay.id == first.id
            # 核对 replay.command.default_overdraft_quota_eq 满足 default_provider_cap_persists_frozen_headroom_and_enforce…
            assert replay.command.default_overdraft_quota_eq == 10
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 通过
            with pytest.raises(ProviderCapExceededError):
                # 等待 ProviderCapReservationService(…).reserve 完成 test_default_provider_cap_persists_frozen_headroom_and…
                await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).reserve(
                    replace(
                        command, attempt_no=2, authorized_quota_eq=Decimal("1"), default_overdraft_quota_eq=Decimal("0")
                    )
                )
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 为 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 准备 settled 场景数据
            settled = await ProviderCapReservationService(SqlAlchemyProviderCapRepository(db)).settle(
                first.id, Decimal("35")
            )
            # 核对 settled.settled_quota_eq 满足 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 的预期契约
            assert settled.settled_quota_eq == 35
            # 核对 settled.overrun_quota_eq 满足 default_provider_cap_persists_frozen_headroom_and_enforces_reduction 的预期契约
            assert settled.overrun_quota_eq == 10
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_default_provider_cap_persists_frozen_headroom_and_enforces_reduction 结束后继续占用该…
        await engine.dispose()
