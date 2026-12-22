"""覆盖测试模块 test supply scheduler runtime 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_supply_scheduler_runtime 的职责、边界和可观察行为。
from dataclasses import replace

# 装配 UTC, datetime, timedelta 依赖，使 test_supply_scheduler_runtime 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_supply_scheduler_runtime 使用标准接口完成其职责
from decimal import Decimal

# 装配 SimpleNamespace 依赖，使 test_supply_scheduler_runtime 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_supply_scheduler_runtime 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql import visitors

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.sql.elements import BinaryExpression

# 复用真实实现 app.domains.supply.scheduler_runtime，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime import (
    BlockReason,
    CandidateFacts,
    CandidateSnapshot,
    InMemorySupplySchedulerRepository,
    NativeBalance,
    SchedulingRequest,
    SnapshotBucket,
    SnapshotMetadata,
    SqlAlchemySupplySchedulerRepository,
    SupplyScheduler,
    UpstreamWindow,
    UpstreamWindowStatus,
    WindowType,
    deserialize_candidate_snapshot,
    serialize_candidate_snapshot,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 1, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _windows 所需的输入、状态或替身。
def _windows(*, relay=False, safety_ratio="1"):
    """为测试场景构造 方法 _windows 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return tuple(
        UpstreamWindow(
            window_type=window,
            native_resource_code=window.value,
            status=UpstreamWindowStatus.AVAILABLE,
            observed_at=NOW,
            stale_at=NOW + timedelta(minutes=10),
            reset_at=NOW + timedelta(hours=5),
            limit_value=Decimal("100"),
            remaining_value=Decimal("90"),
            utilization=Decimal("0.10"),
            unit="percent",
            quality="exact",
            safety_ratio=Decimal(safety_ratio),
            relay_observation=relay,
        )
        for index, window in enumerate((WindowType.FIVE_HOUR, WindowType.WEEKLY, WindowType.MONTHLY))
    )


# 业务意图：为测试场景构造 方法 _candidate 所需的输入、状态或替身。
def _candidate(account_id=1, **overrides):
    """为测试场景构造 方法 _candidate 所需的输入、状态或替身。"""
    # 调用 dict 获取 values，供后续业务分支继续处理。
    values = dict(
        scope_key="enterprise:7",
        pool_id=11,
        provider_id=3,
        account_id=account_id,
        availability_mode="quota_windows",
        quota_required_windows=frozenset({WindowType.FIVE_HOUR, WindowType.WEEKLY, WindowType.MONTHLY}),
        windows=_windows(),
        max_concurrency=2,
    )
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return CandidateFacts(**values)


# 业务意图：为测试场景构造 方法 _request 所需的输入、状态或替身。
def _request(**overrides):
    """为测试场景构造 方法 _request 所需的输入、状态或替身。"""
    # 调用 dict 获取 values，供后续业务分支继续处理。
    values = dict(
        scope_key="enterprise:7",
        enterprise_id=7,
        pool_id=11,
        requested_model="gpt-4.1",
        estimated_quota_eq=Decimal("10"),
        now=NOW,
    )
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(overrides)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SchedulingRequest(**values)


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows

    # 业务意图：为测试场景构造 方法 scalar_one 所需的输入、状态或替身。
    def scalar_one(self):
        """为测试场景构造 方法 scalar_one 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0]

    # 业务意图：为测试场景构造 方法 scalars 所需的输入、状态或替身。
    def scalars(self):
        """为测试场景构造 方法 scalars 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self


# 业务意图：封装测试场景使用的类型 _RawWindowSession 状态、数据或协议替身。
class _RawWindowSession:
    """封装测试场景使用的类型 _RawWindowSession 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, enterprise_id: int) -> None:
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.enterprise_id，作为当前流程的中间状态或输出数据。
        self.enterprise_id = enterprise_id
        # 准备 self.window_statement，作为当前流程的中间状态或输出数据。
        self.window_statement = None
        # 调用 SimpleNamespace 获取 self.membership，供后续业务分支继续处理。
        self.membership = SimpleNamespace(enabled=True, priority_override=None, weight_override=None)
        # 调用 SimpleNamespace 获取 self.pool，供后续业务分支继续处理。
        self.pool = SimpleNamespace(id=11, provider_id=3, status="active")
        # 调用 SimpleNamespace 获取 self.account，供后续业务分支继续处理。
        self.account = SimpleNamespace(
            id=5,
            scope="system",
            scope_key="system",
            provider_id=3,
            availability_mode="quota_windows",
            quota_source_id=None,
            quota_source_scope_key=None,
            manual_status="enabled",
            auth_scheme="none",
            credential_id=None,
            max_concurrency=2,
            priority=100,
            weight=Decimal("1"),
        )
        # 调用 SimpleNamespace 获取 self.provider，供后续业务分支继续处理。
        self.provider = SimpleNamespace(id=3, status="active", provider_type="openai")
        # 调用 SimpleNamespace 获取 self.window，供后续业务分支继续处理。
        self.window = SimpleNamespace(
            window_type="monthly",
            native_resource_code="monthly",
            status="available",
            limit_value=Decimal("100"),
            remaining_value=Decimal("90"),
            utilization=Decimal("0.1"),
            unit="percent",
            reset_at=NOW + timedelta(days=1),
            observed_at=NOW,
            stale_at=NOW + timedelta(minutes=10),
            quality="exact",
        )
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls = 0

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 准备 self.calls，作为当前流程的中间状态或输出数据。
        self.calls += 1
        # 根据 self.calls == 1 选择对应业务分支。
        if self.calls == 1:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _Result(((self.membership, self.pool, self.account, self.provider, None),))
        # 根据 self.calls == 2 选择对应业务分支。
        if self.calls == 2:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _Result()
        # 根据 self.calls == 3 选择对应业务分支。
        if self.calls == 3:
            # 准备 self.window_statement，作为当前流程的中间状态或输出数据。
            self.window_statement = statement
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return _Result((self.window,))
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Result((0,))

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return None


# 业务意图：为测试场景构造 方法 _bound_enterprise_ids 所需的输入、状态或替身。
def _bound_enterprise_ids(statement) -> set[int]:
    """为测试场景构造 方法 _bound_enterprise_ids 所需的输入、状态或替身。"""
    # 调用 set 获取 values，供后续业务分支继续处理。
    values = set()
    # 遍历 visitors.iterate(statement)，逐项执行当前集合的处理逻辑。
    for element in visitors.iterate(statement):
        # 根据 isinstance(element, BinaryExpression) and getattr(element.left, 'key', None) == '… 选择对应业务分支。
        if (
            isinstance(element, BinaryExpression)
            and getattr(element.left, "key", None) == "enterprise_id"
            and isinstance(getattr(element.right, "value", None), int)
        ):
            # 调用 add 完成当前阶段的外部交互或状态处理。
            values.add(element.right.value)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return values


# 业务意图：验证 方法 test_system_account_scheduler_reads_raw_windows_without_enterprise_valuation 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_scheduler_rejects_system_and_requires_explicit_collection() -> None:
    """No global supply or implicit same-name source may enter scheduling."""
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 scheduler_rejects_system_and_requires_explicit_collection 通过
    with pytest.raises(ValueError, match="scope_key"):
        # 调用 _request 完成 test_scheduler_rejects_system_and_requires_explicit_collection 此阶段的边界操作
        _request(scope_key="system", enterprise_id=7)
    # 为 scheduler_rejects_system_and_requires_explicit_collection 准备 session 场景数据
    session = _RawWindowSession(enterprise_id=7)
    # 核对 SqlAlchemySupplySchedulerRepository(…).load_candi…、_request、SqlA… 满足 scheduler_rejects_system_and_requires_exp…
    assert await SqlAlchemySupplySchedulerRepository(session).load_candidates(_request()) == ()


# 业务意图：验证 方法 test_scheduling_request_enterprise_id_is_strict_and_snapshot_round_trips 覆盖的业务场景、约束条件和异常边界。
def test_scheduling_request_enterprise_id_is_strict_and_snapshot_round_trips() -> None:
    """验证 方法 test_scheduling_request_enterprise_id_is_strict_and_snapshot_round_trips 覆盖的业务场景、约束条件和异常边界。"""
    # 遍历 (True, '7', 0, -1)，逐项执行当前集合的处理逻辑。
    for invalid in (True, "7", 0, -1):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ValueError):
            # 调用 _request 完成当前阶段的外部交互或状态处理。
            _request(enterprise_id=invalid)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="scope_key"):
        # 调用 _request 完成当前阶段的外部交互或状态处理。
        _request(scope_key="enterprise:8", enterprise_id=7)

    # 调用 _request 获取 request_value，供后续业务分支继续处理。
    request_value = _request(scope_key="enterprise:7", enterprise_id=7)
    # 调用 CandidateSnapshot 获取 snapshot，供后续业务分支继续处理。
    snapshot = CandidateSnapshot(
        SnapshotBucket.from_request(request_value),
        (_candidate(scope_key="enterprise:7"),),
        SnapshotMetadata(
            version=1,
            fencing_token=1,
            outbox_watermark=0,
            generated_at=NOW,
            data_fresh_until=NOW + timedelta(minutes=1),
        ),
    )
    # 调用 deserialize_candidate_snapshot 获取 restored，供后续业务分支继续处理。
    restored = deserialize_candidate_snapshot(
        serialize_candidate_snapshot(snapshot),
        snapshot.metadata,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert restored.bucket.enterprise_id == 7
    # 保证内部不变量成立，避免无效状态继续传播。
    assert restored.bucket.scope_key == "enterprise:7"


# 业务意图：验证 方法 test_quota_window_uses_native_utilization_safety_ratio 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_quota_window_uses_native_utilization_safety_ratio() -> None:
    """验证 方法 test_quota_window_uses_native_utilization_safety_ratio 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _candidate 获取 candidate，供后续业务分支继续处理。
    candidate = _candidate(
        windows=tuple(replace(item, utilization=Decimal("0.95")) for item in _windows(safety_ratio="0.9"))
    )
    # 调用 schedule 获取 result，供后续业务分支继续处理。
    result = await SupplyScheduler(InMemorySupplySchedulerRepository(candidates=(candidate,))).schedule(_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.selected_account_id is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.decisions[0].first_block_reason is BlockReason.WINDOW_INSUFFICIENT


# 业务意图：验证 方法 test_native_credit_products_are_not_added_together 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_native_credit_products_are_not_added_together() -> None:
    """验证 方法 test_native_credit_products_are_not_added_together 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 balances，作为当前流程的中间状态或输出数据。
    balances = (
        NativeBalance(
            "vendor:product-a",
            Decimal("4"),
            "credit",
            NOW,
            NOW + timedelta(minutes=10),
            floor_value=Decimal("5"),
        ),
        NativeBalance(
            "vendor:product-b",
            Decimal("4"),
            "credit",
            NOW,
            NOW + timedelta(minutes=10),
            floor_value=Decimal("5"),
        ),
    )
    # 调用 _candidate 获取 candidate，供后续业务分支继续处理。
    candidate = _candidate(
        availability_mode="prepaid_balance",
        native_balances=balances,
        windows=(),
    )
    # 调用 schedule 获取 result，供后续业务分支继续处理。
    result = await SupplyScheduler(InMemorySupplySchedulerRepository(candidates=(candidate,))).schedule(
        _request(estimated_quota_eq=Decimal("10"))
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.selected_account_id is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.decisions[0].first_block_reason is BlockReason.NATIVE_BALANCE_FLOOR


# 业务意图：验证 方法 test_relay_observation_does_not_invent_near_exhaustion 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_relay_observation_does_not_invent_near_exhaustion() -> None:
    """验证 方法 test_relay_observation_does_not_invent_near_exhaustion 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 tuple 获取 relay_windows，供后续业务分支继续处理。
    relay_windows = tuple(
        replace(
            item,
            status=UpstreamWindowStatus.EXHAUSTED,
            remaining_value=Decimal("0"),
            utilization=Decimal("1"),
            relay_observation=True,
        )
        for item in _windows(relay=True)
    )
    # 调用 _candidate 获取 candidate，供后续业务分支继续处理。
    candidate = _candidate(windows=relay_windows)
    # 调用 schedule 获取 result，供后续业务分支继续处理。
    result = await SupplyScheduler(InMemorySupplySchedulerRepository(candidates=(candidate,))).schedule(_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.selected_account_id == candidate.account_id


# 业务意图：验证 方法 test_unlimited_account_does_not_require_fake_windows 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_unlimited_account_does_not_require_fake_windows() -> None:
    """验证 方法 test_unlimited_account_does_not_require_fake_windows 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _candidate 获取 candidate，供后续业务分支继续处理。
    candidate = _candidate(availability_mode="unlimited", windows=())
    # 调用 schedule 获取 result，供后续业务分支继续处理。
    result = await SupplyScheduler(InMemorySupplySchedulerRepository(candidates=(candidate,))).schedule(_request())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.selected_account_id == candidate.account_id


# 业务意图：验证 方法 test_pointed_provider_is_never_silently_switched 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_pointed_provider_is_never_silently_switched() -> None:
    """验证 方法 test_pointed_provider_is_never_silently_switched 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _candidate 获取 candidate，供后续业务分支继续处理。
    candidate = _candidate(provider_id=3)
    # 调用 schedule 获取 result，供后续业务分支继续处理。
    result = await SupplyScheduler(InMemorySupplySchedulerRepository(candidates=(candidate,))).schedule(
        _request(pointed_provider_id=4)
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.selected_account_id is None


def test_supported_models_requires_a_collection_of_names() -> None:
    from app.domains.supply.scheduler_runtime.contracts import normalize_supported_models

    assert normalize_supported_models(None) is None
    assert normalize_supported_models([]) == frozenset()
    assert normalize_supported_models(["alpha", "beta", "alpha"]) == frozenset({"alpha", "beta"})
    for value in ("alpha", {"models": ["alpha"]}, {"supported_models": ["alpha"]}):
        with pytest.raises(ValueError, match="supported_models"):
            normalize_supported_models(value)
