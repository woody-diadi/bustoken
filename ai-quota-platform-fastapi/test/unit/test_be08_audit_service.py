"""覆盖测试模块 test be08 audit service 相关的测试场景、业务约束和失败边界。"""

# 模块说明：实现 test_be08_audit_service 的职责、边界和可观察行为。
from __future__ import annotations

# 装配 asynccontextmanager, nullcontext 依赖，使 test_be08_audit_service 使用标准接口完成其职责
from contextlib import asynccontextmanager, nullcontext

# 装配 SimpleNamespace 依赖，使 test_be08_audit_service 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_be08_audit_service 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_be08_audit_service 使用标准接口完成其职责
import pytest

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import audit_service

# 复用真实实现 test.unit.test_be08_read_api_matrix，避免在本模块复制其规则
from test.unit.test_be08_read_api_matrix import Result


# 业务意图：封装测试场景使用的类型 _Session 状态、数据或协议替身。
class _Session:
    """封装测试场景使用的类型 _Session 状态、数据或协议替身。"""

    # 业务意图：初始化 方法 __init__ 所属对象的状态和依赖。
    def __init__(self, *, scalar=None, scalars=(), rows=(), user=None):
        """初始化 方法 __init__ 所属对象的状态和依赖。"""
        # 准备 self.scalar_value，作为当前流程的中间状态或输出数据。
        self.scalar_value = scalar
        # 调用 list 获取 self.scalar_values，供后续业务分支继续处理。
        self.scalar_values = list(scalars)
        # 调用 list 获取 self.rows，供后续业务分支继续处理。
        self.rows = list(rows)
        # 准备 self.user，作为当前流程的中间状态或输出数据。
        self.user = user
        # 准备 self.added，作为当前流程的中间状态或输出数据。
        self.added = []
        # 调用 nullcontext 获取 self.no_autoflush，供后续业务分支继续处理。
        self.no_autoflush = nullcontext()
        # 调用 AsyncMock 获取 self.commit，供后续业务分支继续处理。
        self.commit = AsyncMock()
        # 调用 AsyncMock 获取 self.rollback，供后续业务分支继续处理。
        self.rollback = AsyncMock()

    # 业务意图：为测试场景构造 方法 begin 所需的输入、状态或替身。
    def begin(self):
        """为测试场景构造 方法 begin 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _transaction(self)

    # 业务意图：为测试场景构造 方法 begin_nested 所需的输入、状态或替身。
    def begin_nested(self):
        """为测试场景构造 方法 begin_nested 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return _transaction(self)

    # 业务意图：为测试场景构造 方法 add 所需的输入、状态或替身。
    def add(self, value):
        """为测试场景构造 方法 add 所需的输入、状态或替身。"""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        self.added.append(value)

    # 业务意图：为测试场景构造 方法 flush 所需的输入、状态或替身。
    async def flush(self):
        """为测试场景构造 方法 flush 所需的输入、状态或替身。"""
        # 遍历 self.added，逐项执行当前集合的处理逻辑。
        for value in self.added:
            # 根据 hasattr(value, 'id') 选择对应业务分支。
            if hasattr(value, "id"):
                # 准备 value.id，作为当前流程的中间状态或输出数据。
                value.id = value.id or 5

    # 业务意图：为测试场景构造 方法 scalar 所需的输入、状态或替身。
    async def scalar(self, _statement):
        """为测试场景构造 方法 scalar 所需的输入、状态或替身。"""
        # 根据 self.scalar_values 选择对应业务分支。
        if self.scalar_values:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return self.scalar_values.pop(0)
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.scalar_value

    # 业务意图：为测试场景构造 方法 execute 所需的输入、状态或替身。
    async def execute(self, _statement):
        """为测试场景构造 方法 execute 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return Result(self.rows)

    # 业务意图：为测试场景构造 方法 get 所需的输入、状态或替身。
    async def get(self, _model, _identity):
        """为测试场景构造 方法 get 所需的输入、状态或替身。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return self.user


# 业务意图：为测试场景构造 方法 _transaction 所需的输入、状态或替身。
@asynccontextmanager
async def _transaction(_session):
    """为测试场景构造 方法 _transaction 所需的输入、状态或替身。"""
    # 执行当前表达式，保持其副作用和初始化时序。
    yield


# 业务意图：验证 方法 test_latest_hash_and_single_write_updates_tenant_chain_head 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_latest_hash_and_single_write_updates_tenant_chain_head(monkeypatch) -> None:
    """验证 方法 test_latest_hash_and_single_write_updates_tenant_chain_head 覆盖的业务场景、约束条件和异常边界。"""
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (
        await audit_service._latest_audit_hash(_Session(scalar="previous"), enterprise_id=7, exclude_id=5) == "previous"
    )
    # 调用 _Session 获取 db，供后续业务分支继续处理。
    db = _Session()
    # 调用 SimpleNamespace 获取 head，供后续业务分支继续处理。
    head = SimpleNamespace(last_audit_id=4, last_hash="previous", version=1)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "transactional_session", _transaction)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_lock_chain_head", AsyncMock(return_value=head))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "compute_log_hash", lambda *_args, **_kwargs: "current")
    # 调用 _write_single_audit 获取 audit_id，供后续业务分支继续处理。
    audit_id = await audit_service._write_single_audit(
        db,
        {
            "user_id": 9,
            "action": "key.rotate",
            "target_type": "access_key",
            "target_id": 11,
            "detail": {"safe": True},
            "masked_detail": {"safe": True},
            "enterprise_id": 7,
            "trace_id": "trace-1",
            "is_privileged": True,
            "resource_type": "access_key",
            "resource_id": "11",
            "comment": "rotation",
        },
    )
    # 保证内部不变量成立，避免无效状态继续传播。
    assert audit_id == 5
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db.added[0].prev_hash == "previous"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert db.added[0].log_hash == "current"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert (head.last_audit_id, head.last_hash, head.version) == (5, "current", 2)


# 业务意图：验证 方法 test_audit_log_masks_detail_and_joins_callers_transaction 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_audit_log_masks_detail_and_joins_callers_transaction(monkeypatch) -> None:
    """验证 方法 test_audit_log_masks_detail_and_joins_callers_transaction 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "get_trace_id", lambda: "trace-context")
    # 调用 SimpleNamespace 获取 user，供后续业务分支继续处理。
    user = SimpleNamespace(is_employee=lambda: False)
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(user=user)

    # 调用 log 获取 event_id，供后续业务分支继续处理。
    event_id = await audit_service.AuditService.log(
        session,
        user_id=9,
        action="credential.update",
        detail={"password": "secret", "label": "safe"},
        enterprise_id=7,
    )

    # 准备 event，作为当前流程的中间状态或输出数据。
    event = session.added[0]
    # 保证内部不变量成立，避免无效状态继续传播。
    assert isinstance(event, AuditOutboxEvent)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.event_id == event_id
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.payload["is_privileged"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.payload["trace_id"] == "trace-context"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.payload["detail"]["password"] != "secret"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.payload["detail"]["label"] == "safe"
    # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
    session.commit.assert_not_awaited()


# 业务意图：验证 方法 test_audit_outbox_consumer_is_idempotent 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_audit_outbox_consumer_is_idempotent(monkeypatch) -> None:
    """验证 方法 test_audit_outbox_consumer_is_idempotent 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 SimpleNamespace 获取 event，供后续业务分支继续处理。
    event = SimpleNamespace(
        event_id="event-1",
        enterprise_id=None,
        payload={"action": "one", "enterprise_id": None},
        payload_version=1,
        created_at=audit_service._now(),
        published_at=None,
        processed_at=None,
        audit_log_id=None,
        last_error_code="old",
        version=1,
    )
    # 调用 _Session 获取 session，供后续业务分支继续处理。
    session = _Session(scalar=event)

    # 业务意图：为测试场景构造 方法 factory 所需的输入、状态或替身。
    @asynccontextmanager
    async def factory():
        """为测试场景构造 方法 factory 所需的输入、状态或替身。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield session

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.core.database.async_session", factory)
    # 调用 AsyncMock 获取 writer，供后续业务分支继续处理。
    writer = AsyncMock(return_value=17)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_write_single_audit", writer)

    # 保证内部不变量成立，避免无效状态继续传播。
    assert await audit_service.write_audit_outbox_event("event-1") == 17
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.audit_log_id == 17 and event.processed_at is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.version == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await audit_service.write_audit_outbox_event("event-1") == 17
    # 保证内部不变量成立，避免无效状态继续传播。
    assert writer.await_count == 1


# 业务意图：为测试场景构造 方法 _intent 所需的输入、状态或替身。
def _intent(identity):
    """为测试场景构造 方法 _intent 所需的输入、状态或替身。"""
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return SimpleNamespace(
        id=identity,
        event_id=str(identity),
        enterprise_id=None,
        payload={"action": "test", "enterprise_id": None},
        payload_version=1,
        publish_attempts=0,
        created_at=audit_service._now(),
        published_at=None,
        processed_at=None,
        last_error_code=None,
        available_at=audit_service._now(),
        version=1,
    )


# 业务意图：验证 方法 test_outbox_pass_writes_and_completes_without_publication 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_outbox_pass_writes_and_completes_without_publication(monkeypatch) -> None:
    """验证 方法 test_outbox_pass_writes_and_completes_without_publication 覆盖的业务场景、约束条件和异常边界。"""
    # 调用 _intent 获取 event，供后续业务分支继续处理。
    event = _intent(1)
    # 准备 sessions，作为当前流程的中间状态或输出数据。
    sessions = [_Session(scalar=event), _Session(scalar=None)]

    # 业务意图：为测试场景构造 方法 factory 所需的输入、状态或替身。
    @asynccontextmanager
    async def factory():
        """为测试场景构造 方法 factory 所需的输入、状态或替身。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield sessions.pop(0)

    # 调用 AsyncMock 获取 writer，供后续业务分支继续处理。
    writer = AsyncMock(return_value=17)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.core.database.async_session", factory)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_write_single_audit", writer)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await audit_service.run_audit_outbox_pass() == 1
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    writer.assert_awaited_once()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.audit_log_id == 17 and event.processed_at is not None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert event.published_at >= event.created_at and event.publish_attempts == 1


# 业务意图：验证 方法 test_outbox_defers_poison_event_without_blocking_other_events 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_outbox_defers_poison_event_without_blocking_other_events(monkeypatch) -> None:
    """验证 方法 test_outbox_defers_poison_event_without_blocking_other_events 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 (bad, good)，作为当前流程的中间状态或输出数据。
    bad, good = _intent(1), _intent(2)
    # 准备 before，作为当前流程的中间状态或输出数据。
    before = bad.available_at
    # 准备 sessions，作为当前流程的中间状态或输出数据。
    sessions = [_Session(scalar=bad), _Session(scalar=good), _Session(scalar=None)]

    # 业务意图：为测试场景构造 方法 factory 所需的输入、状态或替身。
    @asynccontextmanager
    async def factory():
        """为测试场景构造 方法 factory 所需的输入、状态或替身。"""
        # 执行当前表达式，保持其副作用和初始化时序。
        yield sessions.pop(0)

    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr("app.core.database.async_session", factory)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_write_single_audit", AsyncMock(side_effect=[ValueError("bad"), 19]))
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await audit_service.run_audit_outbox_pass() == 1
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bad.processed_at is None and bad.published_at is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bad.publish_attempts == 1 and bad.last_error_code == "ValueError"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert bad.available_at > before
    # 保证内部不变量成立，避免无效状态继续传播。
    assert good.processed_at is not None and good.audit_log_id == 19


# 业务意图：验证 方法 test_verify_chain_integrity_reports_only_hash_mismatches 覆盖的业务场景、约束条件和异常边界。
@pytest.mark.asyncio
async def test_verify_chain_integrity_reports_only_hash_mismatches(monkeypatch) -> None:
    """验证 方法 test_verify_chain_integrity_reports_only_hash_mismatches 覆盖的业务场景、约束条件和异常边界。"""
    # 准备 logs，作为当前流程的中间状态或输出数据。
    logs = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(
        "app.utils.hash_utils.verify_chain_integrity",
        lambda _logs: (
            False,
            1,
            [
                {"log_id": 2, "error": "hash_mismatch"},
                {"log_id": 1, "error": "prev_hash_mismatch"},
            ],
        ),
    )
    # 调用 verify_chain_integrity 获取 result，供后续业务分支继续处理。
    result = await audit_service.AuditService.verify_chain_integrity(_Session(rows=logs), enterprise_id=7)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["valid"] is False
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["total"] == 2
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result["broken_at"] == [2]
