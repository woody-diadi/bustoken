"""Real HTTP and immutable ledger reconciliation in an independently owned MySQL schema."""

# 模块说明：实现 test_statement_settlement_mysql 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 test_statement_settlement_mysql 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator, Iterator 依赖，使 test_statement_settlement_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 datetime, timedelta, timezone 依赖，使 test_statement_settlement_mysql 使用标准接口完成其职责
from datetime import datetime, timedelta, timezone

# 装配 Decimal 依赖，使 test_statement_settlement_mysql 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_statement_settlement_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid 依赖，使 test_statement_settlement_mysql 使用标准接口完成其职责
import uuid

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_statement_settlement_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import LanguageMiddleware

# 复用真实实现 app.domains.accounting.models，避免在本模块复制其规则
from app.domains.accounting.models import GatewayRequest, ProviderAttempt, UsageRecord

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api

# 复用真实实现 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import SubscriptionClosingService, _entry

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import (
    CloseUnitRef,
    CostingError,
    Direction,
    EntryType,
    FxSnapshot,
    round_money,
)

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import (
    EnterpriseFxRateVersion,
    SubscriptionBillingCycle,
    UsageCostEntry,
    UsageCostProjection,
)

# 复用真实实现 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import SqlAlchemyCostingRepository

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# 业务意图：只创建、修改和删除本测试拥有的随机数据库。
@pytest.fixture(scope="module")
def settlement_schema() -> Iterator[str]:
    """只创建、修改和删除本测试拥有的随机数据库。"""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_acceptance_schema() as schema:
        # 执行当前表达式，保持其副作用和初始化时序。
        yield schema


# 业务意图：复制演示夹具的合法外键上下文，创建独立事实。
def clone(row, **changes):
    """复制演示夹具的合法外键上下文，创建独立事实。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        column.key: getattr(row, column.key)
        for column in type(row).__table__.columns
        if column.key != "id" and column.computed is None
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return type(row)(**values)


# 业务意图：构造本币尾差或美元固定订阅；模拟证据不接触业务库。
async def case_data(sessions, *, day: int, subscription: bool = False):
    """构造本币尾差或美元固定订阅；模拟证据不接触业务库。"""
    # 调用 datetime 获取 start，供后续业务分支继续处理。
    start = datetime(2026, 8, day, tzinfo=timezone.utc)
    # 准备 end，作为当前流程的中间状态或输出数据。
    end = start + timedelta(days=1)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with sessions() as db:
        # 调用 scalar 获取 owner，供后续业务分支继续处理。
        owner = await db.scalar(select(User).where(User.enterprise_id == 1, User.role == "enterprise_owner"))
        # 保证内部不变量成立，避免无效状态继续传播。
        assert owner is not None
        # 调用 get 获取 template_usage，供后续业务分支继续处理。
        template_usage = await db.get(UsageRecord, 7401)
        # 调用 scalar 获取 template_request，供后续业务分支继续处理。
        template_request = await db.scalar(
            select(GatewayRequest).where(GatewayRequest.request_id == template_usage.request_id)
        )
        # 调用 get 获取 template_attempt，供后续业务分支继续处理。
        template_attempt = await db.get(ProviderAttempt, template_usage.provider_attempt_id)
        # 准备 usages，作为当前流程的中间状态或输出数据。
        usages = []
        # 准备 amounts，作为当前流程的中间状态或输出数据。
        amounts = [Decimal("0.01240656")] + [Decimal("0.0124086")] * 18 + [Decimal("0.0124084")] * 11
        # 遍历 range(2 if subscription else len(amounts))，逐项执行当前集合的处理逻辑。
        for index in range(2 if subscription else len(amounts)):
            # 准备 request_id，作为当前流程的中间状态或输出数据。
            request_id = f"bill-{day}-{index}-{uuid.uuid4().hex[:8]}"
            # 调用 clone 获取 request，供后续业务分支继续处理。
            request = clone(template_request, request_id=request_id, client_idempotency_key=request_id)
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(request)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 调用 clone 获取 attempt，供后续业务分支继续处理。
            attempt = clone(
                template_attempt,
                request_id=request_id,
                dispatch_started_at=start,
                prepared_at=start,
                first_byte_at=start,
                terminal_at=start + timedelta(seconds=1),
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(attempt)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 调用 clone 获取 usage，供后续业务分支继续处理。
            usage = clone(
                template_usage,
                request_id=request_id,
                provider_attempt_id=attempt.id,
                fact_key=request_id,
                fact_payload_hash=uuid.uuid4().hex * 2,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(usage)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 调用 append 完成当前阶段的外部交互或状态处理。
            usages.append(usage)
        # 调用 SqlAlchemyCostingRepository 获取 repository，供后续业务分支继续处理。
        repository = SqlAlchemyCostingRepository(db)
        # 准备 cycle，作为当前流程的中间状态或输出数据。
        cycle = None
        # 根据 subscription 选择对应业务分支。
        if subscription:
            # 调用 get 获取 old_fx，供后续业务分支继续处理。
            old_fx = await db.get(EnterpriseFxRateVersion, 6101)
            # 调用 clone 获取 fx_version，供后续业务分支继续处理。
            fx_version = clone(old_fx, version_no=day, rate=Decimal("7"))
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(fx_version)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 调用 FxSnapshot 获取 fx，供后续业务分支继续处理。
            fx = FxSnapshot("USD", "CNY", Decimal("7"), fx_version.id, "manual", start)
            # 调用 get 获取 template_cycle，供后续业务分支继续处理。
            template_cycle = await db.get(SubscriptionBillingCycle, 8501)
            # 调用 clone 获取 cycle，供后续业务分支继续处理。
            cycle = clone(
                template_cycle,
                period_start=start,
                period_end=end,
                cycle_no=day,
                original_fee_amount=Decimal("10"),
                original_fee_currency="USD",
                fx_rate_version_id=fx_version.id,
                fx_rate_to_base=Decimal("7"),
                base_fee_amount=Decimal("70"),
                allocated_base_cost=Decimal("0"),
                idle_base_cost=Decimal("70"),
                source_statement_item_id=None,
                close_usage_cutoff_id=None,
                close_cursor_usage_record_id=None,
                status="ready",
                closed_at=None,
            )
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(cycle)
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 遍历 usages，逐项执行当前集合的处理逻辑。
            for usage in usages:
                # 调用 add 完成当前阶段的外部交互或状态处理。
                db.add(
                    UsageCostProjection(
                        enterprise_id=1,
                        usage_record_id=usage.id,
                        provider_account_id=3101,
                        cost_mode="subscription",
                        base_currency="CNY",
                        recognized_base_cost=0,
                        statement_confirmed_base_cost=0,
                        pending_subscription_allocation=True,
                        reconciliation_status="pending",
                        costing_status="pending",
                    )
                )
            # 调用 flush 完成当前阶段的外部交互或状态处理。
            await db.flush()
            # 调用 SubscriptionClosingService 获取 closer，供后续业务分支继续处理。
            closer = SubscriptionClosingService(repository)
            # 持续处理当前状态，直到业务退出条件成立。
            while cycle.status != "closed":
                # 调用 run_batch 完成当前阶段的外部交互或状态处理。
                await closer.run_batch(
                    CloseUnitRef.billing_cycle(cycle.id), at=datetime(2026, 9, 12, tzinfo=timezone.utc), batch_size=1
                )
            # 调用 all 获取 projections，供后续业务分支继续处理。
            projections = (
                await db.scalars(
                    select(UsageCostProjection).where(
                        UsageCostProjection.usage_record_id.in_([usage.id for usage in usages]),
                    )
                )
            ).all()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(
                row.costing_status == "valued" and not row.pending_subscription_allocation for row in projections
            )
            # 准备 entries，作为当前流程的中间状态或输出数据。
            entries = ()
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 FxSnapshot 获取 fx，供后续业务分支继续处理。
            fx = FxSnapshot("CNY", "CNY", Decimal(1), None, "same_currency", start)
            # 调用 tuple 获取 entries，供后续业务分支继续处理。
            entries = tuple(
                _entry(
                    event=None,
                    enterprise_id=1,
                    provider_account_id=3101,
                    entry_type=EntryType.PAYG_USAGE,
                    direction=Direction.DEBIT,
                    settlement_amount=amount,
                    settlement_currency="CNY",
                    fx=fx,
                    base_amount=round_money(amount, 6),
                    calculation_snapshot={"rounding_scale": 6},
                    recognition_basis="contract_accrual",
                    occurred_at=start,
                    idempotency_key=f"bill:{usage.id}",
                    usage_record_id=usage.id,
                    cost_version_id=6001,
                )
                for usage, amount in zip(usages, amounts, strict=True)
            )
        # 遍历 entries，逐项执行当前集合的处理逻辑。
        for entry in entries:
            # 调用 append_entry 获取 saved，供后续业务分支继续处理。
            saved = await repository.append_entry(entry)
            # 调用 add 完成当前阶段的外部交互或状态处理。
            db.add(
                UsageCostProjection(
                    enterprise_id=1,
                    usage_record_id=entry.usage_record_id,
                    provider_account_id=3101,
                    cost_mode="subscription" if subscription else "payg",
                    base_currency="CNY",
                    recognized_base_cost=entry.base_amount,
                    statement_confirmed_base_cost=0,
                    pending_subscription_allocation=False,
                    reconciliation_status="pending",
                    costing_status="valued",
                    last_cost_entry_id=saved.id,
                )
            )
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await db.commit()
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(owner=owner, start=start, end=end, usages=usages, cycle=cycle, entries=entries)


# 业务意图：真实路由、事务和语言中间件，仅替换身份为隔离库夹具。
def client_for(sessions, owner):
    """真实路由、事务和语言中间件，仅替换身份为隔离库夹具。"""

    # 验证 database 场景，覆盖预期结果与失败语义。
    async def database() -> AsyncIterator[AsyncSession]:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield db

    # 调用 FastAPI 获取 application，供后续业务分支继续处理。
    application = FastAPI()
    # 调用 add_middleware 完成当前阶段的外部交互或状态处理。
    application.add_middleware(LanguageMiddleware)
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    application.include_router(api.router)
    # 准备 application.dependency_overrides[api.get_db]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_db] = database
    # 准备 application.dependency_overrides[api.get_current_user]，作为当前流程的中间状态或输出数据。
    application.dependency_overrides[api.get_current_user] = lambda: owner
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test")


# 业务意图：导入明确标记 qa_synthetic 的测试账单，并保持凭据引用。
async def import_bill(client, case, *, amount: str, currency: str, basis: str = "official_bill"):
    """导入明确标记 qa_synthetic 的测试账单，并保持凭据引用。"""
    # 准备 identity，作为当前流程的中间状态或输出数据。
    identity = uuid.uuid4().hex
    # 准备 payload，作为当前流程的中间状态或输出数据。
    payload = {
        "provider_id": 1001,
        "account_id": 3101,
        "source": "qa_synthetic",
        "period_start": case.start.isoformat(),
        "period_end": case.end.isoformat(),
    }
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = await client.post("/api/v1/reconciliation-batches", json={**payload, "input_watermark": identity})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201, response.text
    # 准备 batch_id，作为当前流程的中间状态或输出数据。
    batch_id = response.json()["data"]["id"]
    # 调用 post 获取 response，供后续业务分支继续处理。
    response = await client.post(
        "/api/v1/provider-statement-items",
        json={
            **payload,
            "batch_id": batch_id,
            "external_id": identity,
            "raw_hash": identity * 2,
            "source_reference": f"fixture:{identity}",
            "item_kind": "charge" if case.cycle else "usage",
            "upstream_amount": amount,
            "currency": currency,
            "amount_basis": basis,
            "evidence_quality": "exact",
            "observed_at": case.end.isoformat(),
            "confirmed_at": case.end.isoformat(),
        },
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 201, response.text
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return batch_id, {
        "statement_item_id": response.json()["data"]["id"],
        "base_rounding_scale": 12,
        "difference_type": "subscription_fixed_fee" if case.cycle else "payg_statement",
        "subscription_cycle_id": case.cycle.id if case.cycle else None,
    }


# 验证 test deepseek rounding preview confirm apply and concurrent replay 场景，覆盖预期结果与失败语义。
@pytest.mark.asyncio
async def test_deepseek_rounding_preview_confirm_apply_and_concurrent_replay(settlement_schema, monkeypatch):
    # 调用 _account_engine 获取 engine，供后续业务分支继续处理。
    engine = _account_engine(settlement_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 case_data 获取 case，供后续业务分支继续处理。
        case = await case_data(sessions, day=10)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with client_for(sessions, case.owner) as client:
            # 调用 import_bill 获取 (batch, spec)，供后续业务分支继续处理。
            batch, spec = await import_bill(client, case, amount="0.37225376", currency="CNY")
            # 准备 path，作为当前流程的中间状态或输出数据。
            path = f"/api/v1/reconciliation/batches/{batch}"
            # 调用 post 获取 preview，供后续业务分支继续处理。
            preview = await client.post(f"{path}/settlement-preview", json=spec)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert preview.status_code == 200, preview.text
            # 准备 plan，作为当前流程的中间状态或输出数据。
            plan = preview.json()["data"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["original_base"]) == Decimal("0.372257")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["base_currency_difference"]) == Decimal("-0.00000324")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert plan["remaining_base_difference"] == "0"
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["rounding_difference_base"]) == Decimal("-0.00000324")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["price_difference_base"]) == Decimal(plan["fx_difference_base"]) == 0
            # 使用真实用户类型保留角色判断，同时模拟外企身份验证拒绝边界。
            foreign = User(id=case.owner.id, enterprise_id=2, role="enterprise_owner")
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with client_for(sessions, foreign) as outsider:
                # 遍历 ('settlement-preview', 'settlement-match', 'apply-cost-adjustments')，逐项执行当前集合的处理逻辑。
                for suffix in ("settlement-preview", "settlement-match", "apply-cost-adjustments"):
                    # 调用 post 获取 denied，供后续业务分支继续处理。
                    denied = await outsider.post(f"{path}/{suffix}", json=spec)
                    # 保证内部不变量成立，避免无效状态继续传播。
                    assert denied.status_code == 403, denied.text
                # 调用 get 获取 denied，供后续业务分支继续处理。
                denied = await outsider.get(f"{path}/statement-items")
                # 保证内部不变量成立，避免无效状态继续传播。
                assert denied.status_code == 403
            # 调用 post 获取 bad，供后续业务分支继续处理。
            bad = await client.post(f"{path}/settlement-match", json={**spec, "expected_plan_hash": "0" * 64})
            # 保证内部不变量成立，避免无效状态继续传播。
            assert bad.status_code == 409
            # 调用 post 获取 confirmed，供后续业务分支继续处理。
            confirmed = await client.post(
                f"{path}/settlement-match", json={**spec, "expected_plan_hash": plan["plan_hash"]}
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert confirmed.status_code == 201, confirmed.text
            # 准备 original_append，作为当前流程的中间状态或输出数据。
            original_append = SqlAlchemyCostingRepository.append_entry
            # 准备 appended，作为当前流程的中间状态或输出数据。
            appended = 0

            # 验证 interrupted append 场景，覆盖预期结果与失败语义。
            async def interrupted_append(repository, draft):
                # 明确当前作用域对外部状态的读写边界。
                nonlocal appended
                # 准备 appended，作为当前流程的中间状态或输出数据。
                appended += 1
                # 根据 appended == 2 选择对应业务分支。
                if appended == 2:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise CostingError("reconciliation_plan_changed")
                # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
                return await original_append(repository, draft)

            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with monkeypatch.context() as patch:
                # 调用 setattr 完成当前阶段的外部交互或状态处理。
                patch.setattr(SqlAlchemyCostingRepository, "append_entry", interrupted_append)
                # 调用 post 获取 interrupted，供后续业务分支继续处理。
                interrupted = await client.post(f"{path}/apply-cost-adjustments")
                # 保证内部不变量成立，避免无效状态继续传播。
                assert interrupted.status_code == 409
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with sessions() as db:
                # 调用 scalar 获取 partial，供后续业务分支继续处理。
                partial = await db.scalar(
                    select(UsageCostEntry.id).where(
                        UsageCostEntry.source_statement_item_id == spec["statement_item_id"],
                    )
                )
                # 保证内部不变量成立，避免无效状态继续传播。
                assert partial is None, "a failed adjustment must roll back the entire batch"
            # 调用 gather 获取 results，供后续业务分支继续处理。
            results = await asyncio.gather(*(client.post(f"{path}/apply-cost-adjustments") for _ in range(2)))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(result.status_code == 200 for result in results), [r.text for r in results]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert results[0].json()["data"]["adjustment_record_count"] == 30
            # 调用 import_bill 获取 (new_batch, new_spec)，供后续业务分支继续处理。
            new_batch, new_spec = await import_bill(client, case, amount="0.37225376", currency="CNY")
            # 调用 post 获取 duplicate，供后续业务分支继续处理。
            duplicate = await client.post(
                f"/api/v1/reconciliation/batches/{new_batch}/settlement-preview", json=new_spec
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert duplicate.status_code == 409
            # 保证内部不变量成立，避免无效状态继续传播。
            assert duplicate.json()["data"]["error_code"] == "reconciliation_usage_already_confirmed"
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 调用 all 获取 rows，供后续业务分支继续处理。
            rows = (
                await db.scalars(
                    select(UsageCostEntry).where(UsageCostEntry.usage_record_id.in_([u.id for u in case.usages]))
                )
            ).all()
            # 准备 original，作为当前流程的中间状态或输出数据。
            original = [row for row in rows if row.entry_type == "payg_usage"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert sum(row.base_amount for row in original) == Decimal("0.372257")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert sum(row.base_amount if row.direction == "debit" else -row.base_amount for row in rows) == Decimal(
                "0.37225376"
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert sum(
                row.settlement_amount if row.direction == "debit" else -row.settlement_amount for row in rows
            ) == Decimal("0.37225376")
            # 调用 all 获取 projections，供后续业务分支继续处理。
            projections = (
                await db.scalars(
                    select(UsageCostProjection).where(
                        UsageCostProjection.usage_record_id.in_([u.id for u in case.usages])
                    )
                )
            ).all()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(
                row.recognized_base_cost == row.statement_confirmed_base_cost
                and row.reconciliation_status == "confirmed"
                for row in projections
            )
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()


# 验证 test subscription invoice and fx close both currencies and reject display cost 场景，覆盖预期结果与失败语义。
@pytest.mark.asyncio
async def test_subscription_invoice_and_fx_close_both_currencies_and_reject_display_cost(settlement_schema):
    # 调用 _account_engine 获取 engine，供后续业务分支继续处理。
    engine = _account_engine(settlement_schema)
    # 调用 async_sessionmaker 获取 sessions，供后续业务分支继续处理。
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 case_data 获取 case，供后续业务分支继续处理。
        case = await case_data(sessions, day=12, subscription=True)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with client_for(sessions, case.owner) as client:
            # 调用 import_bill 获取 (fake_batch, fake_spec)，供后续业务分支继续处理。
            fake_batch, fake_spec = await import_bill(
                client, case, amount="0.057", currency="USD", basis="quota_valuation"
            )
            # 调用 post 获取 rejected，供后续业务分支继续处理。
            rejected = await client.post(
                f"/api/v1/reconciliation/batches/{fake_batch}/settlement-preview", json=fake_spec
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert rejected.status_code == 409
            # 保证内部不变量成立，避免无效状态继续传播。
            assert rejected.json()["data"]["error_code"] == "reconciliation_official_bill_required"
            # 调用 import_bill 获取 (batch, spec)，供后续业务分支继续处理。
            batch, spec = await import_bill(client, case, amount="9.90", currency="USD")
            # 准备 spec['fx_rate_version_id']，作为当前流程的中间状态或输出数据。
            spec["fx_rate_version_id"] = 6101  # published USD/CNY 7.2
            # 调用 isoformat 获取 spec['fx_effective_at']，供后续业务分支继续处理。
            spec["fx_effective_at"] = case.end.isoformat()
            # 准备 path，作为当前流程的中间状态或输出数据。
            path = f"/api/v1/reconciliation/batches/{batch}"
            # 调用 post 获取 invalid_fx，供后续业务分支继续处理。
            invalid_fx = await client.post(
                f"{path}/settlement-preview", json={**spec, "fx_effective_at": "2020-01-01T00:00:00Z"}
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert invalid_fx.status_code == 409
            # 保证内部不变量成立，避免无效状态继续传播。
            assert invalid_fx.json()["data"]["error_code"] == "reconciliation_fx_confirmation_required"
            # 调用 post 获取 preview，供后续业务分支继续处理。
            preview = await client.post(f"{path}/settlement-preview", json=spec)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert preview.status_code == 200, preview.text
            # 准备 plan，作为当前流程的中间状态或输出数据。
            plan = preview.json()["data"]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["original_settlement"]) == Decimal("10")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["confirmed_base"]) == Decimal("71.28")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["settlement_difference"]) == Decimal("-0.10")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["base_currency_difference"]) == Decimal("1.28")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["price_difference_base"]) == Decimal("-0.7")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert Decimal(plan["fx_difference_base"]) == Decimal("1.98")
            # 调用 post 获取 confirmed，供后续业务分支继续处理。
            confirmed = await client.post(
                f"{path}/settlement-match", json={**spec, "expected_plan_hash": plan["plan_hash"]}
            )
            # 保证内部不变量成立，避免无效状态继续传播。
            assert confirmed.status_code == 201, confirmed.text
            # 调用 post 获取 response，供后续业务分支继续处理。
            response = await client.post(f"{path}/apply-cost-adjustments")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert response.status_code == 200, response.text
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with sessions() as db:
            # 调用 all 获取 entries，供后续业务分支继续处理。
            entries = (
                await db.scalars(select(UsageCostEntry).where(UsageCostEntry.subscription_cycle_id == case.cycle.id))
            ).all()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert sum(
                row.settlement_amount if row.direction == "debit" else -row.settlement_amount for row in entries
            ) == Decimal("9.9")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert sum(row.base_amount if row.direction == "debit" else -row.base_amount for row in entries) == Decimal(
                "71.28"
            )
            # 调用 get 获取 cycle，供后续业务分支继续处理。
            cycle = await db.get(SubscriptionBillingCycle, case.cycle.id)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert cycle.base_fee_amount == Decimal("70") and cycle.original_fee_amount == Decimal("10")
            # 保证内部不变量成立，避免无效状态继续传播。
            assert cycle.source_statement_item_id == spec["statement_item_id"]
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
