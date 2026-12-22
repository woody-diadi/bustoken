"""覆盖测试模块 test be08 costing repository 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_costing_repository 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_be08_costing_repository 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 Decimal 依赖，使 test_be08_costing_repository 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_be08_costing_repository 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_costing_repository 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_costing_repository 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# Assert domain failure semantics instead of accepting arbitrary programming exceptions.
from app.domains.costing.contracts import (
    CostEntryDraft,
    CostingError,
    CostMode,
    Direction,
    EntryType,
    FxSnapshot,
    PricingStrategy,
    UsageValuedEvent,
)

# 复用真实实现 app.domains.costing.repository，避免在本模块复制其规则
from app.domains.costing.repository import (
    SqlAlchemyCostingRepository,
    UsageCostContext,
    _db_time,
    _entry_from_model,
    _utc_time,
    _version,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 0, tzinfo=UTC)
# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None, values=(), one=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value
        # 调用 list 获取 self.values，供后续业务分支继续处理。
        self.values = list(values)
        # 准备 self.one_value，作为当前流程的中间状态或输出数据。
        self.one_value = one

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

    # 业务意图：为测试场景构造 方法 scalar_one 所需的输入、状态或替身。
    def scalar_one(self):
        """为测试场景构造 方法 scalar_one 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values

    # 业务意图：为测试场景构造 方法 first 所需的输入、状态或替身。
    def first(self):
        """为测试场景构造 方法 first 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.values[0] if self.values else None

    # 业务意图：为测试场景构造 方法 one_or_none 所需的输入、状态或替身。
    def one_or_none(self):
        """为测试场景构造 方法 one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.one_value

    # 业务意图：为测试场景构造 方法 one 所需的输入、状态或替身。
    def one(self):
        """为测试场景构造 方法 one 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.one_value


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=(), gets=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.gets，作为当前流程的中间状态或输出数据。
        self.gets = gets or {}
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes = 0

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, model, identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.gets.get((model.__name__, identity))

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes += 1
        # 遍历 enumerate(self.added, 1)，逐项执行当前集合的处理逻辑。
        for index, row in enumerate(self.added, 1):
            # 根据 getattr(row, 'id', None) is None 选择对应业务分支。
            if getattr(row, "id", None) is None:
                # 准备 row.id，作为当前流程的中间状态或输出数据。
                row.id = index
            # 根据 getattr(row, 'version', None) is None 选择对应业务分支。
            if getattr(row, "version", None) is None:
                # 准备 row.version，作为当前流程的中间状态或输出数据。
                row.version = 1


# 业务意图：为测试场景构造 方法 _version_model 所需的输入、状态或替身。
def _version_model(**changes):
    """为测试场景构造 方法 _version_model 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 4,
        "enterprise_id": 7,
        "provider_account_id": 3,
        "version_no": 2,
        "cost_mode": "payg",
        "pricing_strategy": "dimension_rates",
        "settlement_currency": "EUR",
        "formula_version": "v1",
        "effective_from": NOW.replace(tzinfo=None),
        "effective_to": None,
        "minimum_charge": Decimal("0.2"),
        "subscription_fee_amount": None,
        "recognition_method": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 _draft 所需的输入、状态或替身。
def _draft(**changes):
    """为测试场景构造 方法 _draft 所需的输入、状态或替身。"""
    # 调用 FxSnapshot 获取 fx，供后续业务分支继续处理。
    fx = FxSnapshot("EUR", "USD", Decimal("1.2"), 5, "manual", NOW)
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "enterprise_id": 7,
        "provider_account_id": 3,
        "entry_type": EntryType.PAYG_USAGE,
        "direction": Direction.DEBIT,
        "settlement_amount": Decimal("2"),
        "settlement_currency": "EUR",
        "fx": fx,
        "base_amount": Decimal("2.4"),
        "base_currency": "USD",
        "calculation_snapshot": {"fx": {"selected_at": NOW.isoformat()}},
        "recognition_basis": "usage",
        "occurred_at": NOW,
        "idempotency_key": "usage-cost:7:11",
        "payload_hash": "a" * 64,
        "usage_record_id": 11,
        "cost_version_id": 4,
        "quota_eq_amount": Decimal("3"),
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CostEntryDraft(**values)


# 业务意图：为测试场景构造 方法 _entry_model 所需的输入、状态或替身。
def _entry_model(**changes):
    """为测试场景构造 方法 _entry_model 所需的输入、状态或替身。"""
    # 调用 _draft 获取 draft，供后续业务分支继续处理。
    draft = _draft()
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 9,
        "entry_id": "uce_entry",
        "enterprise_id": draft.enterprise_id,
        "provider_account_id": draft.provider_account_id,
        "entry_type": draft.entry_type.value,
        "direction": draft.direction.value,
        "settlement_amount": draft.settlement_amount,
        "settlement_currency": draft.settlement_currency,
        "fx_rate_to_base": draft.fx.rate,
        "fx_rate_version_id": draft.fx.rate_version_id,
        "base_amount": draft.base_amount,
        "base_currency": draft.base_currency,
        "calculation_snapshot": dict(draft.calculation_snapshot),
        "recognition_basis": draft.recognition_basis,
        "occurred_at": NOW.replace(tzinfo=None),
        "idempotency_key": draft.idempotency_key,
        "payload_hash": draft.payload_hash,
        "usage_record_id": draft.usage_record_id,
        "cost_version_id": draft.cost_version_id,
        "subscription_cycle_id": None,
        "subscription_cost_period_id": None,
        "quota_eq_amount": draft.quota_eq_amount,
        "source_statement_item_id": None,
        "reversal_of_id": None,
        "reason_code": None,
        "approved_by_user_id": None,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(**values)


# 业务意图：为测试场景构造 方法 _event 所需的输入、状态或替身。
def _event():
    """为测试场景构造 方法 _event 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return UsageValuedEvent(
        "event-id-valid",
        "b" * 64,
        11,
        7,
        "request-1",
        2,
        3,
        "usage",
        Decimal("3"),
        {"input_tokens": Decimal("10")},
        NOW,
    )


# 业务意图：验证 方法 test_costing_repository_mapping_helpers 覆盖的业务场景、约束条件和异常边界。
def test_costing_repository_mapping_helpers() -> None:
    """验证 方法 test_costing_repository_mapping_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db_time(NOW).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _utc_time(NOW.replace(tzinfo=None)).tzinfo is UTC
    # 调用 _version 获取 version，供后续业务分支继续处理。
    version = _version(_version_model())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert version.cost_mode is CostMode.PAYG
    # 保证内部不变量成立，避免无效状态继续传播。
    assert version.pricing_strategy is PricingStrategy.DIMENSION_RATES
    # 调用 _entry_from_model 获取 persisted，供后续业务分支继续处理。
    persisted = _entry_from_model(_entry_model())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.id == 9 and persisted.draft.fx.rate == Decimal("1.2")


# 业务意图：验证 方法 test_fx_lookup_and_entry_queries_append_and_replay 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_fx_lookup_and_entry_queries_append_and_replay() -> None:
    """验证 方法 test_fx_lookup_and_entry_queries_append_and_replay 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SqlAlchemyCostingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyCostingRepository(_Session())
    # 调用 resolve_fx 获取 same，供后续业务分支继续处理。
    same = await repository.resolve_fx(enterprise_id=7, settlement_currency="USD", base_currency="USD", at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert same.rate == 1 and same.rate_version_id is None

    # 调用 SimpleNamespace 获取 fx_model，供后续业务分支继续处理。
    fx_model = SimpleNamespace(rate=Decimal("1.25"), id=8, source_type="manual")
    # 调用 resolve_fx 获取 fx，供后续业务分支继续处理。
    fx = await SqlAlchemyCostingRepository(_Session([_Result(value=fx_model)])).resolve_fx(
        enterprise_id=7, settlement_currency="EUR", base_currency="USD", at=NOW
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert fx.rate == Decimal("1.25")
    # Missing FX can be retried after the enterprise publishes a rate, but still reports a conflict.
    with pytest.raises(CostingError, match="enterprise_fx_rate_missing") as missing:
        # 调用 resolve_fx 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyCostingRepository(_Session([_Result(value=None)])).resolve_fx(
            enterprise_id=7, settlement_currency="EUR", base_currency="USD", at=NOW
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.value.retryable is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert missing.value.status_code == 409

    # 调用 _entry_model 获取 model，供后续业务分支继续处理。
    model = _entry_model()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await SqlAlchemyCostingRepository(_Session([_Result(value=model)])).get_entry_by_idempotency(7, "key")
    ).id == 9
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await SqlAlchemyCostingRepository(_Session([_Result(value=None)])).get_entry_by_idempotency(7, "key") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await SqlAlchemyCostingRepository(_Session([_Result(values=[model])])).get_cost_entry_for_usage(7, 11)
    ).id == 9

    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=None)])
    # 调用 append_entry 获取 appended，供后续业务分支继续处理。
    appended = await SqlAlchemyCostingRepository(session).append_entry(_draft())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert appended.id == 1 and session.flushes == 1
    # 调用 _entry_from_model 获取 existing，供后续业务分支继续处理。
    existing = _entry_from_model(model)
    # 调用 SqlAlchemyCostingRepository 获取 replay_repo，供后续业务分支继续处理。
    replay_repo = SqlAlchemyCostingRepository(_Session())
    # 调用 AsyncMock 获取 replay_repo.get_entry_by_idempotency，供后续业务分支继续处理。
    replay_repo.get_entry_by_idempotency = AsyncMock(return_value=existing)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await replay_repo.append_entry(_draft()) is existing
    # 调用 AsyncMock 获取 replay_repo.get_entry_by_idempotency，供后续业务分支继续处理。
    replay_repo.get_entry_by_idempotency = AsyncMock(
        return_value=_entry_from_model(_entry_model(payload_hash="c" * 64))
    )
    # Reusing an identity with different payload is a permanent conflict, not a retryable outage.
    with pytest.raises(CostingError, match="usage_cost_entry_payload_conflict") as conflict:
        # 调用 append_entry 完成当前阶段的外部交互或状态处理。
        await replay_repo.append_entry(_draft())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert conflict.value.retryable is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert conflict.value.status_code == 409


# 业务意图：验证 方法 test_usage_and_request_projection_rebuild_paths 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_usage_and_request_projection_rebuild_paths() -> None:
    """验证 方法 test_usage_and_request_projection_rebuild_paths 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 UsageCostContext 获取 context，供后续业务分支继续处理。
    context = UsageCostContext(7, "USD", 6, 3, "enterprise", 4, "standard", NOW, _version(_version_model()), None, ())
    # 调用 SqlAlchemyCostingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyCostingRepository(_Session([_Result(value=None)]))
    # 调用 AsyncMock 获取 repository.rebuild_usage_projection，供后续业务分支继续处理。
    repository.rebuild_usage_projection = AsyncMock(return_value=None)
    # 调用 set_usage_projection 获取 projection，供后续业务分支继续处理。
    projection = await repository.set_usage_projection(
        _event(), context=context, costing_status="pending", pending_subscription=True
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert projection.cost_mode == "payg" and projection.pending_subscription_allocation

    # 调用 SimpleNamespace 获取 existing，供后续业务分支继续处理。
    existing = SimpleNamespace(
        cost_mode="payg",
        costing_status="pending",
        pending_subscription_allocation=False,
        failure_code=None,
        failure_message=None,
        last_cost_entry_id=None,
        version=1,
    )
    # 调用 SqlAlchemyCostingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyCostingRepository(_Session([_Result(value=existing)]))
    # 调用 AsyncMock 获取 repository.rebuild_usage_projection，供后续业务分支继续处理。
    repository.rebuild_usage_projection = AsyncMock(return_value=None)
    # 调用 set_usage_projection 完成当前阶段的外部交互或状态处理。
    await repository.set_usage_projection(_event(), context=context, costing_status="valued", last_entry_id=9)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert existing.version == 2 and existing.last_cost_entry_id == 9

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await SqlAlchemyCostingRepository(_Session([_Result(value=None)])).rebuild_usage_projection(7, 11) is None
    # 调用 SimpleNamespace 获取 usage_projection，供后续业务分支继续处理。
    usage_projection = SimpleNamespace(recognized_base_cost=0, last_cost_entry_id=None)
    # 准备 entries，作为当前流程的中间状态或输出数据。
    entries = [
        SimpleNamespace(base_amount=Decimal("3"), direction="debit", id=4),
        SimpleNamespace(base_amount=Decimal("1"), direction="credit", id=5),
    ]
    # 调用 rebuild_usage_projection 获取 rebuilt，供后续业务分支继续处理。
    rebuilt = await SqlAlchemyCostingRepository(
        _Session([_Result(value=usage_projection), _Result(values=entries)])
    ).rebuild_usage_projection(7, 11)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert rebuilt.recognized_base_cost == Decimal("2") and rebuilt.last_cost_entry_id == 5

    # 准备 rows，作为当前流程的中间状态或输出数据。
    rows = [
        SimpleNamespace(
            recognized_base_cost=Decimal("2"),
            statement_confirmed_base_cost=Decimal("1"),
            pending_subscription_allocation=True,
            costing_status="failed",
            last_cost_entry_id=5,
        )
    ]
    # 调用 SimpleNamespace 获取 enterprise，供后续业务分支继续处理。
    enterprise = SimpleNamespace(base_currency="USD")
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(values=rows), _Result(value=None)], gets={("Enterprise", 7): enterprise})
    # 调用 rebuild_request_projection 获取 request_projection，供后续业务分支继续处理。
    request_projection = await SqlAlchemyCostingRepository(session).rebuild_request_projection(7, "request-1", at=NOW)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request_projection.costing_status == "failed"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert request_projection.pending_subscription_allocation_count == 1


# 业务意图：验证 方法 test_recognized_total 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_recognized_total() -> None:
    """验证 方法 test_recognized_total 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await SqlAlchemyCostingRepository(_Session([_Result(value=Decimal("4.5"))])).recognized_total(7) == Decimal(
        "4.5"
    )
