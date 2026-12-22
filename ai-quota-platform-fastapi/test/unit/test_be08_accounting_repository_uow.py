"""覆盖测试模块 test be08 accounting repository uow 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_accounting_repository_uow 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 UTC, datetime 依赖，使 test_be08_accounting_repository_uow 使用标准接口完成其职责
from datetime import UTC, datetime

# 装配 SimpleNamespace 依赖，使 test_be08_accounting_repository_uow 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_accounting_repository_uow 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_accounting_repository_uow 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.accounting.contracts，避免在本模块复制其规则
from app.domains.accounting.contracts import FactConflictError, OutboxRecord

# 复用真实实现 app.domains.accounting.repository，避免在本模块复制其规则
from app.domains.accounting.repository import (
    SqlAlchemyAccountingRepository,
    SqlAlchemyAccountingUnitOfWork,
    SqlAlchemyAccountingUnitOfWorkFactory,
    _canonical,
    _db_time,
    _outbox_from_model,
    _scope,
    _utc_time,
)


# 调用 datetime 获取 NOW，供后续业务分支继续处理。
NOW = datetime(2026, 8, 9, 0, tzinfo=UTC)
# 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
load_domain_models()


# 业务意图：封装测试场景使用的类型 _Result 状态、数据或协议替身。
class _Result:
    """封装测试场景使用的类型 _Result 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, value=None, first=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.value，作为当前流程的中间状态或输出数据。
        self.value = value
        # 准备 self.first_value，作为当前流程的中间状态或输出数据。
        self.first_value = first

    # 业务意图：为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。
    def scalar_one_or_none(self):
        """为测试场景构造 方法 scalar_one_or_none 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.value

    # 业务意图：为测试场景构造 方法 first 所需的输入、状态或替身。
    def first(self):
        """为测试场景构造 方法 first 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.first_value


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, results=()):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 调用 list 获取 self.results，供后续业务分支继续处理。
        self.results = list(results)
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 调用 AsyncMock 获取 self.flush，供后续业务分支继续处理。
        self.flush = AsyncMock(side_effect=self._flush)
        # 调用 AsyncMock 获取 self.begin，供后续业务分支继续处理。
        self.begin = AsyncMock()
        # 调用 AsyncMock 获取 self.commit，供后续业务分支继续处理。
        self.commit = AsyncMock()
        # 调用 AsyncMock 获取 self.rollback，供后续业务分支继续处理。
        self.rollback = AsyncMock()
        # 调用 AsyncMock 获取 self.close，供后续业务分支继续处理。
        self.close = AsyncMock()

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

    # 业务意图：为测试场景构造 方法 _flush 所需的输入、状态或替身。
    async def _flush(self):
        """为测试场景构造 方法 _flush 所需的输入、状态或替身。"""
        # 遍历 enumerate(self.added, 1)，逐项执行当前集合的处理逻辑。
        for index, row in enumerate(self.added, 1):
            # 根据 getattr(row, 'id', None) is None 选择对应业务分支。
            if getattr(row, "id", None) is None:
                # 准备 row.id，作为当前流程的中间状态或输出数据。
                row.id = index


# 业务意图：为测试场景构造 方法 _event 所需的输入、状态或替身。
def _event(**changes):
    """为测试场景构造 方法 _event 所需的输入、状态或替身。"""
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = {
        "event_id": "c" * 64,
        "enterprise_id": 7,
        "aggregate_id": "usage-1",
        "event_type": "usage.valued",
        "payload_version": 1,
        "payload_hash": "a" * 64,
        "payload": {"usage_record_id": 1, "correction_group_key": "group"},
        "occurred_at": NOW,
    }
    # 调用 update 完成当前阶段的外部交互或状态处理。
    values.update(changes)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return OutboxRecord(**values)


# 业务意图：验证 方法 test_accounting_mapping_helpers 覆盖的业务场景、约束条件和异常边界。
def test_accounting_mapping_helpers() -> None:
    """验证 方法 test_accounting_mapping_helpers 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _db_time(NOW).tzinfo is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _utc_time(NOW.replace(tzinfo=None)).tzinfo is UTC
    # 调用 _canonical 获取 canonical，供后续业务分支继续处理。
    canonical = _canonical({"id": 1, "code": "gpt", "model_family": "gpt"})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert canonical.code == "gpt"
    # 调用 _scope 获取 scope，供后续业务分支继续处理。
    scope = _scope(
        {
            "accounting_scope": "department",
            "user_id": 1,
            "user_primary_department_id": 2,
            "access_key_id": 3,
            "department_id": 2,
            "attributes": {"safe": True},
        }
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert scope.department_id == 2
    # 调用 SimpleNamespace 获取 model，供后续业务分支继续处理。
    model = SimpleNamespace(
        id=1,
        event_id="c" * 64,
        enterprise_id=7,
        aggregate_id="usage-1",
        event_type="usage.valued",
        payload_version=1,
        payload_hash="a" * 64,
        payload={"correction_group_key": "group"},
        occurred_at=NOW.replace(tzinfo=None),
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert _outbox_from_model(model).correction_group_key == "group"


# 业务意图：验证 方法 test_accounting_outbox_queries_replay_conflict_and_insert 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_accounting_outbox_queries_replay_conflict_and_insert() -> None:
    """验证 方法 test_accounting_outbox_queries_replay_conflict_and_insert 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SqlAlchemyAccountingRepository 获取 repository，供后续业务分支继续处理。
    repository = SqlAlchemyAccountingRepository(
        _Session([_Result(value=None), _Result(value=None), _Result(first=None)])
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await repository.get_fact(7, 1) is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await repository.get_fact_by_key(7, "fact") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await repository.correction_exists(7, 1)

    # 调用 SimpleNamespace 获取 existing_model，供后续业务分支继续处理。
    existing_model = SimpleNamespace(
        id=1,
        event_id="c" * 64,
        enterprise_id=7,
        aggregate_id="usage-1",
        event_type="usage.valued",
        payload_version=1,
        payload_hash="a" * 64,
        payload={},
        occurred_at=NOW.replace(tzinfo=None),
    )
    # 调用 append_outbox 获取 replayed，供后续业务分支继续处理。
    replayed = await SqlAlchemyAccountingRepository(_Session([_Result(value=existing_model)])).append_outbox(_event())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert replayed.id == 1
    repo = SqlAlchemyAccountingRepository(_Session([_Result(value=existing_model), _Result(value=None)]))
    assert await repo.get_usage_outbox(7, 1) == replayed
    assert await repo.get_usage_outbox(7, 2) is None
    # 准备 existing_model.payload_hash，作为当前流程的中间状态或输出数据。
    existing_model.payload_hash = "b" * 64
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(FactConflictError, match="outbox_payload_conflict"):
        # 调用 append_outbox 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyAccountingRepository(_Session([_Result(value=existing_model)])).append_outbox(_event())

    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session([_Result(value=None)])
    # 调用 append_outbox 获取 inserted，供后续业务分支继续处理。
    inserted = await SqlAlchemyAccountingRepository(session).append_outbox(_event())
    # 保证内部不变量成立，避免无效状态继续传播。
    assert inserted.id == 1 and session.flush.await_count == 1


# 业务意图：验证 方法 test_accounting_unit_of_work_commit_rollback_and_factory 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_accounting_unit_of_work_commit_rollback_and_factory() -> None:
    """验证 方法 test_accounting_unit_of_work_commit_rollback_and_factory 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session()

    # 业务意图：为测试场景构造 方法 factory 所需的输入、状态或替身。
    def factory():
        """为测试场景构造 方法 factory 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return session

    # 调用 SqlAlchemyAccountingUnitOfWork 获取 uow，供后续业务分支继续处理。
    uow = SqlAlchemyAccountingUnitOfWork(factory)
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with uow as active:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert active.repository is not None
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await active.commit()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    session.commit.assert_awaited_once()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    session.close.assert_awaited_once()

    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    async with SqlAlchemyAccountingUnitOfWork(lambda: session):
        # 执行当前业务语句，保持流程状态和副作用可追踪。
        pass
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    session.rollback.assert_awaited_once()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyAccountingUnitOfWork(factory).commit()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(RuntimeError):
        # 调用 rollback 完成当前阶段的外部交互或状态处理。
        await SqlAlchemyAccountingUnitOfWork(factory).rollback()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(SqlAlchemyAccountingUnitOfWorkFactory(factory)(), SqlAlchemyAccountingUnitOfWork)
