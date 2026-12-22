"""覆盖测试模块 test be08 quota persistence 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_quota_persistence 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_quota_persistence 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 Decimal 依赖，使 test_be08_quota_persistence 使用标准接口完成其职责
from decimal import Decimal

# 装配 pytest 依赖，使 test_be08_quota_persistence 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.supply.quota_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.quota_runtime.contracts import (
    QuotaDataQuality,
    QuotaObservationResult,
    QuotaObservationSource,
    QuotaObservationStatus,
    QuotaResourceKey,
    QuotaWindowSnapshot,
    QuotaWindowStatus,
    QuotaWindowType,
)

# 复用真实实现 app.domains.supply.quota_runtime.persistence，避免在本模块复制其规则
from app.domains.supply.quota_runtime.persistence import (
    AccountQuotaProjectionService,
    PersistQuotaObservationCommand,
    QuotaProjectionPersistenceResult,
    SqlAlchemyQuotaProjectionRepository,
    _db_datetime,
    _evidence_hash,
    _evidence_payload,
    _json_value,
    _resource_values,
    _scope_parts,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 0, tzinfo=UTC)
# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 业务意图：为测试场景构造 方法 _resource 所需的输入、状态或替身。
def _resource(
    window_type: QuotaWindowType = QuotaWindowType.WEEKLY,
    *,
    code: str = "weekly",
) -> QuotaWindowSnapshot:
    """为测试场景构造 方法 _resource 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaWindowSnapshot(
        window_type=window_type,
        native_resource_code=code,
        status=QuotaWindowStatus.AVAILABLE,
        limit_value=Decimal("100"),
        used_value=Decimal("25"),
        remaining_value=Decimal("75"),
        utilization=Decimal("0.25"),
        unit="requests" if window_type is not QuotaWindowType.BALANCE else "CNY",
        reset_at=NOW + timedelta(days=1) if window_type is not QuotaWindowType.BALANCE else None,
        observed_at=NOW,
        stale_at=NOW + timedelta(hours=1),
        source=QuotaObservationSource.ACTIVE_HTTP,
        quality=QuotaDataQuality.EXACT,
        attributes={"available": True},
    )


# 业务意图：为测试场景构造 方法 _result 所需的输入、状态或替身。
def _result(**changes) -> QuotaObservationResult:
    """为测试场景构造 方法 _result 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "account_id": 3,
        "source_code": "source_deepseek",
        "source_version": "v1",
        "status": QuotaObservationStatus.SUCCEEDED,
        "resources": (
            _resource(),
            _resource(QuotaWindowType.BALANCE, code="CNY"),
        ),
        "observed_at": NOW,
        "completed_at": NOW + timedelta(milliseconds=125),
        "payload_hash": None,
        "metadata": {"decimal": Decimal("1.2"), "enabled": True},
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return QuotaObservationResult(**values)


# 业务意图：验证 方法 test_quota_persistence_value_and_command_contracts 覆盖的业务场景、约束条件和异常边界。
def test_quota_persistence_value_and_command_contracts() -> None:
    """验证 方法 test_quota_persistence_value_and_command_contracts 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _scope_parts("system", None) == ("system", "system")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _scope_parts("enterprise:7", 7) == ("enterprise", "enterprise:7")
    # 遍历 (('enterprise:7', None), ('enterprise:8', 7), ('enterprise:0', 0))，逐项执行当前集合的处理逻辑。
    for scope, enterprise in (("enterprise:7", None), ("enterprise:8", 7), ("enterprise:0", 0)):
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(ValueError):
            # 调用 _scope_parts 完成当前阶段的外部交互或状态处理。
            _scope_parts(scope, enterprise)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db_datetime(None) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db_datetime(NOW).tzinfo is None
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="timezone-aware"):
        # 调用 _db_datetime 完成当前阶段的外部交互或状态处理。
        _db_datetime(NOW.replace(tzinfo=None))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value(Decimal("1.2")) == "1.2"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value(NOW).endswith("Z")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value(QuotaWindowStatus.AVAILABLE) == "available"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _json_value({"x": (1, True)}) == {"x": [1, True]}
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(TypeError, match="unsupported quota evidence"):
        # 调用 _json_value 完成当前阶段的外部交互或状态处理。
        _json_value(object())

    # 调用 _result 获取 result，供后续业务分支继续处理。
    result = _result()
    # 调用 _evidence_payload 获取 payload，供后续业务分支继续处理。
    payload = _evidence_payload(result)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert payload["status"] == "succeeded" and payload["failure"] is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert set(payload["resources"]) == {"balance:CNY", "weekly:weekly"}
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(_evidence_hash(result, payload)) == 64
    # 调用 _result 获取 explicit，供后续业务分支继续处理。
    explicit = _result(payload_hash="f" * 64)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _evidence_hash(explicit, payload) == "f" * 64
    # 调用 _resource_values 获取 values，供后续业务分支继续处理。
    values = _resource_values(_resource())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values["status"] == "available" and values["observed_at"].tzinfo is None

    # 调用 PersistQuotaObservationCommand 获取 command，供后续业务分支继续处理。
    command = PersistQuotaObservationCommand(
        7,
        "enterprise:7",
        QuotaObservationSource.ACTIVE_HTTP,
        result,
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert command.enterprise_id == 7
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="observation source"):
        # 调用 PersistQuotaObservationCommand 完成当前阶段的外部交互或状态处理。
        PersistQuotaObservationCommand(7, "enterprise:7", "active_http", result)
    # 调用 QuotaResourceKey 获取 key，供后续业务分支继续处理。
    key = QuotaResourceKey(QuotaWindowType.WEEKLY, "weekly")
    # 调用 QuotaProjectionPersistenceResult 获取 projection，供后续业务分支继续处理。
    projection = QuotaProjectionPersistenceResult(
        1,
        False,
        frozenset(),
        frozenset(),
        frozenset(),
        {key: 1},
    )
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(TypeError):
        # 准备 projection.resource_versions[key]，作为当前流程的中间状态或输出数据。
        projection.resource_versions[key] = 2
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(ValueError, match="observation_id"):
        # 调用 QuotaProjectionPersistenceResult 完成当前阶段的外部交互或状态处理。
        QuotaProjectionPersistenceResult(0, False, frozenset(), frozenset(), frozenset(), {})


# 业务意图：封装测试场景使用的类型 _ResultRow 状态、数据或协议替身。
class _ResultRow:
    """封装测试场景使用的类型 _ResultRow 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 准备 self.flushes，作为当前流程的中间状态或输出数据。
        self.flushes = 0

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.results.pop(0)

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
        # 遍历 enumerate(self.added, start=1)，逐项执行当前集合的处理逻辑。
        for index, value in enumerate(self.added, start=1):
            # 根据 getattr(value, 'id', None) is None 选择对应业务分支。
            if getattr(value, "id", None) is None:
                # 准备 value.id，作为当前流程的中间状态或输出数据。
                value.id = index
            # 根据 getattr(value, 'version', None) is None 选择对应业务分支。
            if getattr(value, "version", None) is None:
                # 准备 value.version，作为当前流程的中间状态或输出数据。
                value.version = 1


# 业务意图：验证 方法 test_sql_projection_creates_observation_window_epoch_and_balance 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_sql_projection_creates_observation_window_epoch_and_balance() -> None:
    """验证 方法 test_sql_projection_creates_observation_window_epoch_and_balance 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_ResultRow(None), _ResultRow(9001), _ResultRow(None), _ResultRow(None)])
    # 调用 PersistQuotaObservationCommand 获取 command，供后续业务分支继续处理。
    command = PersistQuotaObservationCommand(
        7,
        "enterprise:7",
        QuotaObservationSource.ACTIVE_HTTP,
        _result(),
    )
    # 调用 persist 获取 persisted，供后续业务分支继续处理。
    persisted = await SqlAlchemyQuotaProjectionRepository(session).persist(command)
    # 调用 QuotaResourceKey 获取 weekly，供后续业务分支继续处理。
    weekly = QuotaResourceKey(QuotaWindowType.WEEKLY, "weekly")
    # 调用 QuotaResourceKey 获取 balance，供后续业务分支继续处理。
    balance = QuotaResourceKey(QuotaWindowType.BALANCE, "CNY")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.observation_id == 1 and not persisted.observation_replayed
    # 保证内部不变量成立，避免无效状态继续传播。
    assert persisted.applied_resources == frozenset({weekly, balance})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert len(session.added) == 3
    # 调用 next 获取 weekly_row，供后续业务分支继续处理。
    weekly_row = next(row for row in session.added if getattr(row, "window_type", None) == "weekly")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert weekly_row.reset_count_cycle_id == 9001
    # 保证内部不变量成立，避免无效状态继续传播。
    assert weekly_row.current_cycle_reset_count == 0


# 业务意图：验证 方法 test_projection_service_delegates 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_projection_service_delegates() -> None:
    """验证 方法 test_projection_service_delegates 覆盖的业务场景、约束条件和异常边界。"""

    # 业务意图：封装测试场景使用的类型 Repository 状态、数据或协议替身。
    class Repository:
        """封装测试场景使用的类型 Repository 状态、数据或协议替身。"""

        # 业务意图：为测试场景构造 方法 persist 所需的输入、状态或替身。
        async def persist(self, command):
            """为测试场景构造 方法 persist 所需的输入、状态或替身。"""
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return command.scope_key

    # 调用 PersistQuotaObservationCommand 获取 command，供后续业务分支继续处理。
    command = PersistQuotaObservationCommand(
        7,
        "enterprise:7",
        QuotaObservationSource.ACTIVE_HTTP,
        _result(),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await AccountQuotaProjectionService(Repository()).persist(command) == "enterprise:7"
