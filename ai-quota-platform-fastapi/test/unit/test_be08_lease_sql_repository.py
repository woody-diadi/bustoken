"""覆盖测试模块 test be08 lease sql repository 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_lease_sql_repository 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime, timedelta 依赖，使 test_be08_lease_sql_repository 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 AsyncMock, MagicMock 依赖，使 test_be08_lease_sql_repository 使用标准接口完成其职责
from unittest.mock import AsyncMock, MagicMock

# 装配 pytest 依赖，使 test_be08_lease_sql_repository 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用真实实现 app.domains.supply.scheduler_runtime.contracts，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.contracts import (
    AccountLeaseConflictError,
    AccountLeaseFenceError,
    AcquireAccountLeaseCommand,
)

# 复用真实实现 app.domains.supply.scheduler_runtime.leases，避免在本模块复制其规则
from app.domains.supply.scheduler_runtime.leases import (
    SqlAlchemyAccountLeaseRepository,
    _db_datetime,
    _lease_record,
    _required_utc,
    _utc_datetime,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 0, tzinfo=UTC)


# 业务意图：为测试场景构造 方法 _row 所需的输入、状态或替身。
def _row(**changes):
    """为测试场景构造 方法 _row 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "id": 1,
        "lease_id": "lease-id-valid",
        "enterprise_id": 7,
        "scope_key": "enterprise:7",
        "account_id": 3,
        "request_id": "request-1",
        "attempt_no": 1,
        "acquired_at": NOW.replace(tzinfo=None),
        "expires_at": (NOW + timedelta(minutes=1)).replace(tzinfo=None),
        "heartbeat_at": None,
        "released_at": None,
        "version": 1,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return values


# 业务意图：封装测试场景使用的类型 _Mappings 状态、数据或协议替身。
class _Mappings:
    """封装测试场景使用的类型 _Mappings 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)

    # 业务意图：为测试场景构造 方法 one_or_none 所需的输入、状态或替身。
    def one_or_none(self):
        """为测试场景构造 方法 one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows[0] if self.rows else None

    # 业务意图：为测试场景构造 方法 all 所需的输入、状态或替身。
    def all(self):
        """为测试场景构造 方法 all 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.rows


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, rows=(), *, rowcount=1, primary_key=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.rows，作为当前流程的中间状态或输出数据。
        self.rows = rows
        # 准备 self.rowcount，作为当前流程的中间状态或输出数据。
        self.rowcount = rowcount
        # 准备 self.inserted_primary_key，作为当前流程的中间状态或输出数据。
        self.inserted_primary_key = primary_key

    # 业务意图：为测试场景构造 方法 mappings 所需的输入、状态或替身。
    def mappings(self):
        """为测试场景构造 方法 mappings 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _Mappings(self.rows)


# 业务意图：为测试场景构造 方法 _repo 所需的输入、状态或替身。
def _repo(*results):
    """为测试场景构造 方法 _repo 所需的输入、状态或替身。"""
    # 调用 MagicMock 获取 session，供后续业务分支继续处理。
    session = MagicMock(spec=AsyncSession)
    # 调用 AsyncMock 获取 session.execute，供后续业务分支继续处理。
    session.execute = AsyncMock(side_effect=list(results))
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SqlAlchemyAccountLeaseRepository(session), session


# 业务意图：验证 方法 test_lease_sql_time_and_mapping_contracts 覆盖的业务场景、约束条件和异常边界。
def test_lease_sql_time_and_mapping_contracts() -> None:
    """验证 方法 test_lease_sql_time_and_mapping_contracts 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db_datetime(NOW).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _utc_datetime(NOW.replace(tzinfo=None)).tzinfo is UTC
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _required_utc(NOW, "now") == NOW
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _required_utc(NOW.replace(tzinfo=None), "now").tzinfo is UTC
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseConflictError):
        # 调用 _required_utc 完成当前阶段的外部交互或状态处理。
        _required_utc(None, "now")
    # 调用 _lease_record 获取 record，供后续业务分支继续处理。
    record = _lease_record(_row())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert record.lease_id == "lease-id-valid" and record.enterprise_id == 7
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(TypeError):
        # 调用 SqlAlchemyAccountLeaseRepository 完成当前阶段的外部交互或状态处理。
        SqlAlchemyAccountLeaseRepository(object())


# 业务意图：验证 方法 test_lease_sql_queries_insert_fences_and_recovery 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_lease_sql_queries_insert_fences_and_recovery() -> None:
    """验证 方法 test_lease_sql_queries_insert_fences_and_recovery 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _repo 获取 (repository, _session)，供后续业务分支继续处理。
    repository, _session = _repo(_Result([_row()]), _Result([]))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with repository.lease_guard():
        # 保证内部不变量成立，避免无效状态继续传播。
        assert await repository.get_attempt_lease(
            scope_key="enterprise:7", request_id="request-1", attempt_no=1, for_update=True
        )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await repository.get_lease(scope_key="enterprise:7", lease_id="missing", for_update=False) is None

    # 调用 AcquireAccountLeaseCommand 获取 command，供后续业务分支继续处理。
    command = AcquireAccountLeaseCommand(
        7,
        "enterprise:7",
        3,
        "request-1",
        1,
        "lease-id-valid",
        2,
        NOW,
        NOW + timedelta(minutes=1),
    )
    # 调用 _repo 获取 (repository, _session)，供后续业务分支继续处理。
    repository, _session = _repo(_Result(primary_key=(1,)), _Result([_row()]))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (await repository.insert_lease(command)).id == 1
    # 调用 _repo 获取 (repository, _session)，供后续业务分支继续处理。
    repository, _session = _repo(_Result(primary_key=()), _Result([]))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseConflictError):
        # 调用 insert_lease 完成当前阶段的外部交互或状态处理。
        await repository.insert_lease(command)

    # 调用 _lease_record 获取 record，供后续业务分支继续处理。
    record = _lease_record(_row())
    # 调用 _repo 获取 (repository, _session)，供后续业务分支继续处理。
    repository, _session = _repo(_Result(rowcount=0))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseFenceError):
        # 调用 heartbeat_lease 完成当前阶段的外部交互或状态处理。
        await repository.heartbeat_lease(
            record=record,
            expected_version=1,
            now=NOW,
            expires_at=NOW + timedelta(minutes=2),
        )
    # 调用 _repo 获取 (repository, _session)，供后续业务分支继续处理。
    repository, _session = _repo(_Result(rowcount=0))
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(AccountLeaseFenceError):
        # 调用 release_lease 完成当前阶段的外部交互或状态处理。
        await repository.release_lease(record=record, expected_version=1, now=NOW)
    # 调用 _repo 获取 (repository, _session)，供后续业务分支继续处理。
    repository, _session = _repo(_Result([]))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await repository.recover_expired_leases(scope_key="enterprise:7", account_id=3, now=NOW) == ()
