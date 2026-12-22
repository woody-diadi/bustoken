"""Regression for the real HTTP body contracts and net-cost adjustment orchestration."""

# 模块说明：实现 test_reconciliation_mutations 的职责、边界和可观察行为。

# 装配 Decimal 依赖，使 test_reconciliation_mutations 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 test_reconciliation_mutations 使用标准接口完成其职责
import json

# 装配 SimpleNamespace 依赖，使 test_reconciliation_mutations 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_reconciliation_mutations 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_reconciliation_mutations 使用标准接口完成其职责
import pytest

# 装配 Request 依赖，使 test_reconciliation_mutations 使用标准接口完成其职责
from starlette.requests import Request

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import api

# 复用真实实现 app.domains.costing，避免在本模块复制其规则
from app.domains.costing import reconciliation_mutations as mutations

# 复用真实实现 app.domains.costing.application，避免在本模块复制其规则
from app.domains.costing.application import PaygCostCalculator

# 复用真实实现 app.domains.costing.contracts，避免在本模块复制其规则
from app.domains.costing.contracts import CostingError, PricingStrategy

# 复用真实实现 app.domains.costing.models，避免在本模块复制其规则
from app.domains.costing.models import ProviderStatementItem, ReconciliationMatch

# 复用真实实现 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import SqlAlchemyCostingRepository

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 test.unit.test_be08_costing_repository，避免在本模块复制其规则
from test.unit.test_be08_costing_repository import _Result, _Session

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result

# 复用真实实现 test.unit.test_costing_application，避免在本模块复制其规则
from test.unit.test_costing_application import NOW, _dimension_rates, _event, _fx, _version


# 业务意图：本地化仅改变展示消息，机器错误码与 HTTP 状态保持稳定。
@pytest.mark.parametrize(
    "language,message", [("zh-CN", "该对账批次已关闭"), ("en", "This reconciliation batch is closed")]
)
def test_reconciliation_error_localization_keeps_machine_contract(language, message):
    """本地化仅改变展示消息，机器错误码与 HTTP 状态保持稳定。"""
    # 调用 set 获取 token，供后续业务分支继续处理。
    token = api._current_language.set(language)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 _error 获取 response，供后续业务分支继续处理。
        response = api._error(Request({"type": "http", "headers": []}), CostingError("reconciliation_batch_closed"))
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 reset 完成当前阶段的外部交互或状态处理。
        api._current_language.reset(token)
    # 调用 loads 获取 body，供后续业务分支继续处理。
    body = json.loads(response.body)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert response.status_code == 409 and body["message"] == message
    # 保证内部不变量成立，避免无效状态继续传播。
    assert body["data"]["error_code"] == "reconciliation_batch_closed"


# 业务意图：真实 HTTP 验证两个不同 DTO，不允许直接调用函数掩盖类型接错。
@pytest.mark.asyncio
async def test_statement_and_match_http_contracts_accept_their_own_fields(monkeypatch):
    """真实 HTTP 验证两个不同 DTO，不允许直接调用函数掩盖类型接错。"""
    # 调用 SimpleNamespace 获取 batch，供后续业务分支继续处理。
    batch = SimpleNamespace(
        id=2, enterprise_id=1, provider_id=20, account_id=30, status="pending", matcher_rule_version="cost-match-v1"
    )
    # 调用 SimpleNamespace 获取 session，供后续业务分支继续处理。
    session = SimpleNamespace(
        get=AsyncMock(return_value=batch),
        execute=AsyncMock(return_value=Result([batch])),
        added=[],
        rollback=AsyncMock(),
    )
    # 准备 session.add，作为当前流程的中间状态或输出数据。
    session.add = session.added.append
    # 调用 AsyncMock 获取 session.refresh，供后续业务分支继续处理。
    session.refresh = AsyncMock()

    # 验证 commit 场景，覆盖预期结果与失败语义。
    async def commit(_db):
        # 遍历 session.added，逐项执行当前集合的处理逻辑。
        for row in session.added:
            # 准备 row.id，作为当前流程的中间状态或输出数据。
            row.id = 70

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api, "_commit", commit)
    # 调用 FastAPI 获取 app，供后续业务分支继续处理。
    app = FastAPI()
    # 调用 include_router 完成当前阶段的外部交互或状态处理。
    app.include_router(api.router)
    # 准备 app.dependency_overrides[get_db]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[get_db] = lambda: session
    # 准备 app.dependency_overrides[get_current_user]，作为当前流程的中间状态或输出数据。
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=3, enterprise_id=1, role="enterprise_owner", is_admin=lambda: False)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 调用 post 获取 statement，供后续业务分支继续处理。
        statement = await client.post(
            "/api/v1/provider-statement-items",
            json={
                "batch_id": 2,
                "provider_id": 20,
                "account_id": 30,
                "external_id": "qa-statement",
                "item_kind": "usage",
                "period_start": "2026-08-08T00:00:00Z",
                "period_end": "2026-08-09T00:00:00Z",
                "upstream_amount": "4",
                "currency": "CNY",
                "source": "qa_synthetic",
                "raw_hash": "a" * 64,
                "observed_at": "2026-08-09T00:00:00Z",
            },
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert statement.status_code == 201, statement.text
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(session.added[-1], ProviderStatementItem)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert session.added[-1].external_id == "qa-statement"
        # 调用 post 获取 match，供后续业务分支继续处理。
        match = await client.post(
            "/api/v1/reconciliation/batches/2/match",
            json={
                "statement_item_id": 70,
                "difference_type": "payg_statement",
                "base_currency_difference": "0",
                "evidence_snapshot": {"fixture": True},
            },
        )
        # 保证内部不变量成立，避免无效状态继续传播。
        assert match.status_code == 201, match.text
        # 保证内部不变量成立，避免无效状态继续传播。
        assert isinstance(session.added[-1], ReconciliationMatch)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert session.added[-1].evidence_snapshot["base_currency_difference"] == "0"


# 业务意图：提供不可变的 4 元计提和独立账单，使用真实领域算法计算差额。
def setup_case(monkeypatch, amount="5"):
    """提供不可变的 4 元计提和独立账单，使用真实领域算法计算差额。"""
    # 调用 calculate 获取 entry，供后续业务分支继续处理。
    entry = PaygCostCalculator.calculate(
        _event(),
        version=_version(PricingStrategy.DIMENSION_RATES),
        fx=_fx(),
        rounding_scale=6,
        rate_lines=_dimension_rates(),
    )
    # 调用 SimpleNamespace 获取 batch，供后续业务分支继续处理。
    batch = SimpleNamespace(id=2, enterprise_id=1, provider_id=20, account_id=30, status="pending", version=1)
    # 调用 SimpleNamespace 获取 match，供后续业务分支继续处理。
    match = SimpleNamespace(
        id=1,
        supersedes_match_id=None,
        status="confirmed",
        match_quality="exact",
        statement_item_id=70,
        usage_cost_entry_id=80,
        usage_record_id=10,
        difference_type="payg_statement",
        matched_at=NOW,
        allocation_scope="request",
        evidence_snapshot={"base_currency_difference": str(Decimal(amount) - 4)},
    )
    # 调用 SimpleNamespace 获取 statement，供后续业务分支继续处理。
    statement = SimpleNamespace(
        id=70,
        enterprise_id=1,
        batch_id=2,
        provider_id=20,
        account_id=30,
        evidence_quality="exact",
        confirmed_at=NOW,
        upstream_amount=Decimal(amount),
        currency="CNY",
    )

    # 验证 get 场景，覆盖预期结果与失败语义。
    async def get(model, _identity):
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return SimpleNamespace(cost_rounding_scale=2) if model is Enterprise else statement

    # 调用 SimpleNamespace 获取 session，供后续业务分支继续处理。
    session = SimpleNamespace(
        get=get,
        execute=AsyncMock(side_effect=[Result([match]), Result([70])]),
        scalar=AsyncMock(return_value="request-1"),
    )
    # 调用 SimpleNamespace 获取 repository，供后续业务分支继续处理。
    repository = SimpleNamespace(
        get_entry_by_id=AsyncMock(return_value=SimpleNamespace(draft=entry)),
        get_version_by_id=AsyncMock(return_value=_version(PricingStrategy.DIMENSION_RATES)),
        append_entry=AsyncMock(),
        confirm_usage_statement=AsyncMock(),
        rebuild_usage_projection=AsyncMock(),
        rebuild_request_projection=AsyncMock(),
    )
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(mutations, "SqlAlchemyCostingRepository", lambda _db: repository)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return session, batch, match, statement, repository, entry


# 验证 test apply adjustments appends net difference once and rebuilds projections 场景，覆盖预期结果与失败语义。
@pytest.mark.asyncio
@pytest.mark.parametrize("amount,difference", [("5", "1"), ("3", "-1"), ("4", "0")])
async def test_apply_adjustments_appends_net_difference_once_and_rebuilds_projections(monkeypatch, amount, difference):
    # 调用 setup_case 获取 (session, batch, _match, _statement, repository, original)，供后续业务分支继续处理。
    session, batch, _match, _statement, repository, original = setup_case(monkeypatch, amount)
    # 调用 apply_statement_adjustments 完成当前阶段的外部交互或状态处理。
    await mutations.apply_statement_adjustments(session, batch, approved_by_user_id=3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert original.base_amount == Decimal("4")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert batch.status == "completed" and batch.matched_record_count == 1
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    repository.confirm_usage_statement.assert_awaited_once_with(
        1, 10, match_id=1, confirmed_base_amount=Decimal(amount)
    )
    # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
    repository.rebuild_usage_projection.assert_awaited_once_with(1, 10)
    # 根据 difference != '0' 选择对应业务分支。
    if difference != "0":
        # 准备 adjustment，作为当前流程的中间状态或输出数据。
        adjustment = repository.append_entry.call_args.args[0]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert adjustment.signed_base_amount == Decimal(difference)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert adjustment.source_statement_item_id == 70
        # 保证内部不变量成立，避免无效状态继续传播。
        assert batch.adjustment_record_count == 1
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        repository.append_entry.assert_not_awaited()
        # 保证内部不变量成立，避免无效状态继续传播。
        assert batch.adjustment_record_count == 0
    # 准备 count，作为当前流程的中间状态或输出数据。
    count = repository.append_entry.await_count
    # 调用 apply_statement_adjustments 完成当前阶段的外部交互或状态处理。
    await mutations.apply_statement_adjustments(session, batch, approved_by_user_id=3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert repository.append_entry.await_count == count


# 验证 test unconfirmed or inconsistent evidence does not complete batch 场景，覆盖预期结果与失败语义。
@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["pending", "scope", "currency", "difference", "unsupported"])
async def test_unconfirmed_or_inconsistent_evidence_does_not_complete_batch(monkeypatch, invalid):
    # 调用 setup_case 获取 (session, batch, match, statement, repository, _)，供后续业务分支继续处理。
    session, batch, match, statement, repository, _ = setup_case(monkeypatch)
    # 根据 invalid == 'pending' 选择对应业务分支。
    if invalid == "pending":
        # 准备 match.status，作为当前流程的中间状态或输出数据。
        match.status = "proposed"
    # 根据 invalid == 'scope' 选择对应业务分支。
    if invalid == "scope":
        # 准备 statement.account_id，作为当前流程的中间状态或输出数据。
        statement.account_id = 999
    # 根据 invalid == 'currency' 选择对应业务分支。
    if invalid == "currency":
        # 准备 statement.currency，作为当前流程的中间状态或输出数据。
        statement.currency = "USD"
    # 根据 invalid == 'difference' 选择对应业务分支。
    if invalid == "difference":
        # 准备 match.evidence_snapshot，作为当前流程的中间状态或输出数据。
        match.evidence_snapshot = {"base_currency_difference": "999"}
    # 根据 invalid == 'unsupported' 选择对应业务分支。
    if invalid == "unsupported":
        # 准备 match.difference_type，作为当前流程的中间状态或输出数据。
        match.difference_type = "fx"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError):
        # 调用 apply_statement_adjustments 完成当前阶段的外部交互或状态处理。
        await mutations.apply_statement_adjustments(session, batch, approved_by_user_id=3)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert batch.status == "pending"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    repository.append_entry.assert_not_awaited()


# 业务意图：金额相等也记为已确认，另一批次不能再次对同一用量计提差额。
@pytest.mark.asyncio
async def test_confirmation_survives_zero_difference_and_rejects_another_match():
    """金额相等也记为已确认，另一批次不能再次对同一用量计提差额。"""
    # 调用 SimpleNamespace 获取 projection，供后续业务分支继续处理。
    projection = SimpleNamespace(last_reconciliation_match_id=None, version=1)
    # 调用 SqlAlchemyCostingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyCostingRepository(_Session([_Result(value=projection), _Result(value=projection)]))
    # 调用 confirm_usage_statement 完成当前阶段的外部交互或状态处理。
    await repository.confirm_usage_statement(1, 10, match_id=7, confirmed_base_amount=Decimal("4"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.statement_confirmed_base_cost == Decimal("4")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.reconciliation_status == "confirmed"
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(CostingError, match="reconciliation_usage_already_confirmed"):
        # 调用 confirm_usage_statement 完成当前阶段的外部交互或状态处理。
        await repository.confirm_usage_statement(1, 10, match_id=8, confirmed_base_amount=Decimal("5"))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.statement_confirmed_base_cost == Decimal("4")


# 业务意图：请求级确认金额和状态来自下属用量，不应在重建后退回 pending。
@pytest.mark.asyncio
async def test_confirmed_usage_rolls_up_to_request_status():
    """请求级确认金额和状态来自下属用量，不应在重建后退回 pending。"""
    # 调用 SimpleNamespace 获取 usage，供后续业务分支继续处理。
    usage = SimpleNamespace(
        recognized_base_cost=Decimal("4"),
        statement_confirmed_base_cost=Decimal("4"),
        pending_subscription_allocation=False,
        costing_status="valued",
        reconciliation_status="confirmed",
        last_cost_entry_id=5,
        last_reconciliation_match_id=7,
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(
        [_Result(values=[usage]), _Result(value=None)], gets={("Enterprise", 1): SimpleNamespace(base_currency="CNY")}
    )
    # 调用 rebuild_request_projection 获取 projection，供后续业务分支继续处理。
    projection = await SqlAlchemyCostingRepository(session).rebuild_request_projection(1, "request-1", at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.reconciliation_status == "confirmed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.statement_confirmed_base_cost == Decimal("4")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.last_reconciliation_match_id == 7
