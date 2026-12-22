"""Expired reservations progress past retained liabilities without weakening current-row claims."""

# 装配 asyncio 依赖，使 test_reservation_fairness_mysql 使用标准接口完成其职责
import asyncio

# 装配 datetime, timedelta 依赖，使 test_reservation_fairness_mysql 使用标准接口完成其职责
from datetime import datetime, timedelta

# 装配 Any 依赖，使 test_reservation_fairness_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_reservation_fairness_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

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


# 为 reservation_fairness_mysql 准备 ReservationModel 场景数据
ReservationModel = type[QuotaReservation] | type[AccountWindowReservation] | type[ProviderUsageCapReservation]
# 为 reservation_fairness_mysql 准备 MODELS 场景数据
MODELS = (QuotaReservation, AccountWindowReservation, ProviderUsageCapReservation)


async def isolate(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Keep the full seed while removing unrelated expiry candidates from each scenario."""
    # Keep the unchanged full schema/seed while making old fixture rows ineligible.
    async with sessions() as db, db.begin():
        # 逐轮处理 MODELS，使 isolate 按声明的范围推进
        for model in MODELS:
            # 等待 db.execute 完成 isolate 此阶段的边界操作
            await db.execute(update(model).values(expires_at=(NOW + timedelta(days=2)).replace(tzinfo=None)))


async def state(
    sessions: async_sessionmaker[AsyncSession], request_id: str, *, unknown: bool, now: datetime, expires: datetime
) -> None:
    """Commit a legal parent-owned attempt transition and align its reservation expiries."""
    # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
    async with sessions() as db, db.begin():
        # Real producers serialize attempt changes through the same existing request identity.
        await db.execute(
            select(GatewayRequest)
            .where(GatewayRequest.enterprise_id == 1, GatewayRequest.request_id == request_id)
            .with_for_update()
        )
        # 等待 db.execute 完成 state 此阶段的边界操作
        await db.execute(
            update(ProviderAttempt)
            .where(ProviderAttempt.request_id == request_id)
            .values(
                status="unknown_usage" if unknown else "cancelled",
                may_have_consumed=unknown,
                terminal_at=None if unknown else now,
                reconciliation_required=unknown,
                unknown_usage_deadline_at=now + timedelta(days=1) if unknown else None,
            )
        )
        # 等待 db.execute 完成 state 此阶段的边界操作
        await db.execute(
            update(GatewayRequest)
            .where(GatewayRequest.request_id == request_id)
            .values(status="unknown_usage" if unknown else "failed")
        )
        # 逐轮处理 MODELS，使 state 按声明的范围推进
        for model in MODELS:
            # 等待 db.execute 完成 state 此阶段的边界操作
            await db.execute(update(model).where(model.request_id == request_id).values(expires_at=expires))


@pytest.mark.asyncio
@pytest.mark.parametrize("model", MODELS)
async def test_expiry_batch_advances_past_unknown_without_releasing_it(
    model: ReservationModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A retained earliest row cannot prevent a later safe expiry from using the batch budget."""
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 expiry_batch_advances_past_unknown_without_releasing_it 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 expiry_batch_advances_past_unknown_without_releasing_it 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 expiry_batch_advances_past_unknown_without_releasing_it 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 isolate 完成 test_expiry_batch_advances_past_unknown_without_releasing_it 此阶段的边界操作
            await isolate(sessions)
            # 为 expiry_batch_advances_past_unknown_without_releasing_it 准备 (_, head, _) 场景数据
            _, head, _ = await gateway_case(sessions)
            # 为 expiry_batch_advances_past_unknown_without_releasing_it 准备 (_, tail, _) 场景数据
            _, tail, _ = await gateway_case(sessions)
            # 为 expiry_batch_advances_past_unknown_without_releasing_it 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 等待 state 完成 test_expiry_batch_advances_past_unknown_without_releasing_it 此阶段的边界操作
            await state(sessions, head.request_id, unknown=True, now=now, expires=now - timedelta(minutes=2))
            # 等待 state 完成 test_expiry_batch_advances_past_unknown_without_releasing_it 此阶段的边界操作
            await state(sessions, tail.request_id, unknown=False, now=now, expires=now - timedelta(minutes=1))
            # LIMIT applies to eligible identities, so retained liability cannot starve this safe tail.
            hints = await worker._reservation_candidates(model, now=now, limit=1)
            # 核对 hints[索引].request_id、tail.request_id、len、hints 满足 expiry_batch_advances_past_unknown_without_releasing…
            assert len(hints) == 1 and hints[0].request_id == tail.request_id
            # 核对 worker._expire_reservations、model、now 满足 expiry_batch_advances_past_unknown_without_releasing_it 的预期契约
            assert await worker._expire_reservations(model, now=now, limit=1) == 1
            # 核对 worker._expire_reservations、model、now 满足 expiry_batch_advances_past_unknown_without_releasing_it 的预期契约
            assert await worker._expire_reservations(model, now=now, limit=1) == 0
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 expiry_batch_advances_past_unknown_without_releasing_it 准备 first 场景数据
                first = await db.scalar(select(model).where(model.request_id == head.request_id))
                # 为 expiry_batch_advances_past_unknown_without_releasing_it 准备 last 场景数据
                last = await db.scalar(select(model).where(model.request_id == tail.request_id))
                # 核对 first.status、model、QuotaReservation 满足 expiry_batch_advances_past_unknown_without_releasing_it 的预期…
                assert first.status == ("active" if model is QuotaReservation else "reserved")
                # 核对 last.status、model、ProviderUsageCapReservation 满足 expiry_batch_advances_past_unknown_without_releas…
                assert last.status == ("released" if model is ProviderUsageCapReservation else "expired")
                # 依据 model、QuotaReservation 区分处理路径，保证 test_expiry_batch_advances_past_unknown_without_releasing_it 只执行适…
                if model is QuotaReservation:
                    # 核对 last.remaining_reserved_quota_eq 满足 expiry_batch_advances_past_unknown_without_releasing_it 的预…
                    assert last.remaining_reserved_quota_eq == 0
                    # 核对 last.authorized_quota_eq、last.overrun_quota_eq、last.released_unu… 满足 expiry_batch_advances_pas…
                    assert (
                        last.authorized_quota_eq + last.overrun_quota_eq
                        == last.settled_quota_eq + last.remaining_reserved_quota_eq + last.released_unused_quota_eq
                    )
                # 依据 model、ProviderUsageCapReservation 区分处理路径，保证 test_expiry_batch_advances_past_unknown_without_releas…
                if model is ProviderUsageCapReservation:
                    # 核对 last.released_quota_eq、last.authorized_quota_eq 满足 expiry_batch_advances_past_unknown_without_…
                    assert last.released_quota_eq == last.authorized_quota_eq
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_expiry_batch_advances_past_unknown_without_releasing_it 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("model", MODELS)
async def test_candidate_becomes_unknown_before_request_claim_stays_reserved(
    model: ReservationModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A post-discovery upstream liability wins the current-row claim and stays reserved."""
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 isolate 完成 test_candidate_becomes_unknown_before_request_claim_stays_reserved 此阶段的边界操作
            await isolate(sessions)
            # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 准备 (_, request, _) 场景数据
            _, request, _ = await gateway_case(sessions)
            # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 等待 state 完成 test_candidate_becomes_unknown_before_request_claim_stays_reserved 此阶段的边界操作
            await state(sessions, request.request_id, unknown=False, now=now, expires=now - timedelta(seconds=1))
            # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 准备 original 场景数据
            original = worker.request_row
            # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 准备 advanced 场景数据
            advanced = False

            # 定义异步函数 become_unknown，接收 session
            async def become_unknown(session: AsyncSession, **kwargs: Any) -> GatewayRequest | None:
                # 复用并允许修改外层函数的状态 advanced
                nonlocal advanced
                # 依据 advanced 区分处理路径，保证 become_unknown 只执行适用分支
                if not advanced:
                    # 为 become_unknown 准备 advanced 场景数据
                    advanced = True
                    # A legitimate writer commits before R is claimed; discovery is only a hint.
                    await state(sessions, request.request_id, unknown=True, now=now, expires=now - timedelta(seconds=1))
                # 将 original、session、kwargs 交还调用方，作为 become_unknown 的处理结果
                return await original(session, **kwargs)

            # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 替换此处依赖，使测试输入和外部副作用可控
            monkeypatch.setattr(worker, "request_row", become_unknown)
            # 核对 asyncio.wait_for、worker._expire_reservations、model、now 满足 candidate_becomes_unknown_before_request_cla…
            assert await asyncio.wait_for(worker._expire_reservations(model, now=now, limit=1), 5) == 0
            # 核对 advanced 满足 candidate_becomes_unknown_before_request_claim_stays_reserved 的预期契约
            assert advanced
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 为 candidate_becomes_unknown_before_request_claim_stays_reserved 准备 row 场景数据
                row = await db.scalar(select(model).where(model.request_id == request.request_id))
                # 核对 row.status、model、QuotaReservation 满足 candidate_becomes_unknown_before_request_claim_stays_reserved…
                assert row.status == ("active" if model is QuotaReservation else "reserved")
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_candidate_becomes_unknown_before_request_claim_stays_reserved 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
async def test_quota_and_supply_discovery_keep_distinct_consumption_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    """Preserve the existing quota status rule and the stronger supply terminal-consumption rule."""
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 quota_and_supply_discovery_keep_distinct_consumption_rules 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 quota_and_supply_discovery_keep_distinct_consumption_rules 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 quota_and_supply_discovery_keep_distinct_consumption_rules 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 isolate 完成 test_quota_and_supply_discovery_keep_distinct_consumption_rules 此阶段的边界操作
            await isolate(sessions)
            # 为 quota_and_supply_discovery_keep_distinct_consumption_rules 准备 (_, request, _) 场景数据
            _, request, _ = await gateway_case(sessions)
            # 为 quota_and_supply_discovery_keep_distinct_consumption_rules 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 等待 state 完成 test_quota_and_supply_discovery_keep_distinct_consumption_rules 此阶段的边界操作
            await state(sessions, request.request_id, unknown=False, now=now, expires=now)
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_quota_and_supply_discovery_keep_distinct_consumption_rules 此阶段的边界操作
                await db.execute(
                    update(ProviderAttempt)
                    .where(ProviderAttempt.request_id == request.request_id)
                    .values(may_have_consumed=True, terminal_at=None)
                )
            # Quota historically checks status only; supply additionally retains potential nonterminal consumption.
            assert len(await worker._reservation_candidates(QuotaReservation, now=now, limit=1)) == 1
            # 逐轮处理 AccountWindowReservation、ProviderUsageCapReservation，使 test_quota_and_supply_discovery_keep_distinct…
            for model in (AccountWindowReservation, ProviderUsageCapReservation):
                # 核对 worker._reservation_candidates、model、now 满足 quota_and_supply_discovery_keep_distinct_consumption_r…
                assert await worker._reservation_candidates(model, now=now, limit=1) == []
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 等待 db.execute 完成 test_quota_and_supply_discovery_keep_distinct_consumption_rules 此阶段的边界操作
                await db.execute(
                    update(ProviderAttempt)
                    .where(ProviderAttempt.request_id == request.request_id)
                    .values(terminal_at=now)
                )
            # 逐轮处理 MODELS，使 test_quota_and_supply_discovery_keep_distinct_consumption_rules 按声明的范围推进
            for model in MODELS:
                # 核对 len、worker._reservation_candidates、model、now 满足 quota_and_supply_discovery_keep_distinct_consumpti…
                assert len(await worker._reservation_candidates(model, now=now, limit=1)) == 1
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_quota_and_supply_discovery_keep_distinct_consumption_rules 结束后继续占用该资源
            await engine.dispose()


@pytest.mark.asyncio
async def test_quota_excludes_other_attempt_but_supply_checks_only_own_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Quota guards every attempt on a request while each supply row owns one attempt."""

    # 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
    from test.integration.test_statement_settlement_mysql import clone

    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 quota_excludes_other_attempt_but_supply_checks_only_own_attempt 准备 engine 场景数据
        engine = _account_engine(schema)
        # 为 quota_excludes_other_attempt_but_supply_checks_only_own_attempt 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 quota_excludes_other_attempt_but_supply_checks_only_own_attempt 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(worker, "async_session", sessions)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 isolate 完成 test_quota_excludes_other_attempt_but_supply_checks_only_own_attempt 此阶段的边界操作
            await isolate(sessions)
            # 为 quota_excludes_other_attempt_but_supply_checks_only_own_attempt 准备 (_, request, _) 场景数据
            _, request, _ = await gateway_case(sessions)
            # 为 quota_excludes_other_attempt_but_supply_checks_only_own_attempt 准备 now 场景数据
            now = (NOW + timedelta(minutes=20)).replace(tzinfo=None)
            # 等待 state 完成 test_quota_excludes_other_attempt_but_supply_checks_only_own_attempt 此阶段的边界操作
            await state(sessions, request.request_id, unknown=False, now=now, expires=now)
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 为 quota_excludes_other_attempt_but_supply_checks_only_own_attempt 准备 first 场景数据
                first = await db.scalar(select(ProviderAttempt).where(ProviderAttempt.request_id == request.request_id))
                # 通过 db.add 维护 test_quota_excludes_other_attempt_but_supply_checks_only_own_attempt 的阶段集合，使后续成员处理基于最新状态
                db.add(
                    clone(
                        first,
                        attempt_no=2,
                        upstream_idempotency_key=request.request_id + "-other",
                        status="unknown_usage",
                        may_have_consumed=True,
                        terminal_at=None,
                        unknown_usage_deadline_at=now + timedelta(days=1),
                    )
                )
            # 核对 worker._reservation_candidates、QuotaReservation、now 满足 quota_excludes_other_attempt_but_supply_checks_…
            assert await worker._reservation_candidates(QuotaReservation, now=now, limit=1) == []
            # 逐轮处理 AccountWindowReservation、ProviderUsageCapReservation，使 test_quota_excludes_other_attempt_but_supply_…
            for model in (AccountWindowReservation, ProviderUsageCapReservation):
                # 核对 len、worker._reservation_candidates、model、now 满足 quota_excludes_other_attempt_but_supply_checks_onl…
                assert len(await worker._reservation_candidates(model, now=now, limit=1)) == 1
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_quota_excludes_other_attempt_but_supply_checks_only_own_attempt 结束后继续占用该资源
            await engine.dispose()
