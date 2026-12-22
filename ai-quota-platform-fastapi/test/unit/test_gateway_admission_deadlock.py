"""Admission retries own fresh transactions and preserve failure/cancellation boundaries."""

# Use driver-shaped errors and observable context exits, without a live database in unit tests.
import asyncio

# 装配 asynccontextmanager 依赖，使 test_gateway_admission_deadlock 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 SimpleNamespace 依赖，使 test_gateway_admission_deadlock 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_gateway_admission_deadlock 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, Mock 依赖，使 test_gateway_admission_deadlock 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 装配 DriverError 依赖，使 test_gateway_admission_deadlock 使用标准接口完成其职责
from pymysql.err import OperationalError as DriverError

# 装配 pytest 依赖，使 test_gateway_admission_deadlock 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError, OperationalError

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import gateway_production as module

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError


def database_error(code: int = 1213) -> OperationalError:
    """Represent the SQLAlchemy/aiomysql wrapper used by production."""
    # Classification must use the numeric driver code, never a match on message text.
    return OperationalError("statement", {}, DriverError(code, "test database error"))


def lifecycle_case(monkeypatch: pytest.MonkeyPatch, *, commit_error: BaseException | None = None) -> tuple[Any, ...]:
    """Expose session ownership and transaction exits around the real admission helper."""
    # Each factory invocation has a distinct identity; close/rollback order is part of the assertion.
    events: list[str] = []
    # 为 lifecycle_case 准备 sessions 场景数据
    sessions: list[Any] = []

    @asynccontextmanager
    async def transaction(index: int) -> Any:
        """Record whether the attempt committed or fully unwound."""
        # 通过 events.append 维护 transaction 的阶段集合，使后续成员处理基于最新状态
        events.append(f"begin:{index}")
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 空值
            yield
            # Commit errors happen after the helper prepared its return value.
            if index == 0 and commit_error is not None:
                # 终止 transaction 此条失败路径，将异常交给调用方决定后续处理
                raise commit_error
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException:
            # 通过 events.append 维护 transaction 的阶段集合，使后续成员处理基于最新状态
            events.append(f"rollback:{index}")
            # 终止 transaction 此条失败路径，将异常交给调用方决定后续处理
            raise
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 通过 events.append 维护 transaction 的阶段集合，使后续成员处理基于最新状态
            events.append(f"commit:{index}")

    @asynccontextmanager
    async def factory() -> Any:
        """Retain only a context trace, not a shared session across retries."""
        # 为 factory 准备 index 场景数据
        index = len(sessions)
        # 为 factory 准备 session 场景数据
        session = SimpleNamespace(begin=lambda: transaction(index))
        # 通过 sessions.append 维护 factory 的阶段集合，使后续成员处理基于最新状态
        sessions.append(session)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 session
            yield session
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 通过 events.append 维护 factory 的阶段集合，使后续成员处理基于最新状态
            events.append(f"close:{index}")

    # Keep idempotency and insertion outcomes controllable while exercising production transaction ownership.
    lifecycle = module.SqlAlchemyGatewayLifecycle(factory, redis=SimpleNamespace())
    # 为 lifecycle_case 准备 lifecycle._replay_admission 场景数据
    lifecycle._replay_admission = AsyncMock(return_value=None)
    # 为 lifecycle_case 准备 lifecycle._insert_admission 场景数据
    lifecycle._insert_admission = AsyncMock(return_value=("admitted", False))
    # 为 lifecycle_case 准备 command 场景数据
    command = SimpleNamespace(context=SimpleNamespace(), identity=SimpleNamespace(client_idempotency_key="idem"))
    # 为 lifecycle_case 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(module, "request_state_from_model", lambda row, _quota: row)
    # 将 lifecycle、command、sessions、events 交还调用方，作为 lifecycle_case 的处理结果
    return lifecycle, command, sessions, events


@pytest.mark.parametrize("stage", ["insert", "commit"])
async def test_deadlock_restarts_only_after_transaction_and_session_exit(
    monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    """A 1213 anywhere in admission restarts after complete cleanup, including replay."""
    # The winning attempt must receive the exact same frozen command on a different session.
    error = database_error()
    # 为 deadlock_restarts_only_after_transaction_and_session_exit 准备 (lifecycle, command, sessions, events) 场景数据
    lifecycle, command, sessions, events = lifecycle_case(
        monkeypatch, commit_error=error if stage == "commit" else None
    )
    # 依据 stage 区分处理路径，保证 test_deadlock_restarts_only_after_transaction_and_session_exit 只执行适用分支
    if stage == "insert":
        # 为 deadlock_restarts_only_after_transaction_and_session_exit 准备 lifecycle._insert_admission.side_effect 场景数据
        lifecycle._insert_admission.side_effect = [error, ("admitted", False)]
    # Admission alone never invokes a network dispatcher or a settlement port.
    result = await lifecycle.admit(command)
    # 为 deadlock_restarts_only_after_transaction_and_session_exit 准备 expected_count 场景数据
    expected_count = 2
    # 核对 expected_count、len、sessions 满足 deadlock_restarts_only_after_transaction_and_session_exit 的预期契约
    assert len(sessions) == expected_count
    # 核对 events、entry、index、range、expected_count 满足 deadlock_restarts_only_after_transaction_and_session_exit 的预期契约
    assert events == [
        entry
        for index in range(expected_count)
        for entry in (
            f"begin:{index}",
            f"{'commit' if index == expected_count - 1 else 'rollback'}:{index}",
            f"close:{index}",
        )
    ]
    # 核对 result 满足 deadlock_restarts_only_after_transaction_and_session_exit 的预期契约
    assert result == ("admitted", False)
    # 核对 all、command、call、lifecycle._replay_admission.await_args_list、cal… 满足 deadlock_restarts_only_after_transaction_…
    assert all(call.args[0] is command for call in lifecycle._replay_admission.await_args_list)


async def test_deadlock_retry_budget_is_two(monkeypatch: pytest.MonkeyPatch) -> None:
    """Persistent contention propagates the third victim error instead of spinning."""
    # No fourth session may open, and the final failed transaction is also closed.
    lifecycle, command, sessions, events = lifecycle_case(monkeypatch)
    # 按此处筛选与映射规则准备 errors，限定后续处理的数据范围
    errors = [database_error() for _ in range(3)]
    # 为 deadlock_retry_budget_is_two 准备 lifecycle._insert_admission.side_effect 场景数据
    lifecycle._insert_admission.side_effect = errors
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 deadlock_retry_budget_is_two 通过
    with pytest.raises(OperationalError) as caught:
        # 等待 lifecycle.admit 完成 test_deadlock_retry_budget_is_two 此阶段的边界操作
        await lifecycle.admit(command)
    # 核对 caught.value、errors 满足 deadlock_retry_budget_is_two 的预期契约
    assert caught.value is errors[-1]
    # 核对 len、sessions、events 满足 deadlock_retry_budget_is_two 的预期契约
    assert len(sessions) == 3 and events[-2:] == ["rollback:2", "close:2"]


@pytest.mark.parametrize(
    "error",
    [
        database_error(1205),
        database_error(2013),
        database_error(2006),
        OperationalError("sql", {}, RuntimeError("1213")),
        GatewayStateError("quota_account_unavailable"),
        asyncio.CancelledError(),
    ],
)
async def test_non_deadlock_errors_and_cancellation_do_not_retry(
    monkeypatch: pytest.MonkeyPatch, error: BaseException
) -> None:
    """Neither ambiguous commits nor business failures or cancellation are replayable."""
    # Driver codes, not exception text, authorize the retry.
    lifecycle, command, sessions, events = lifecycle_case(monkeypatch)
    # 为 non_deadlock_errors_and_cancellation_do_not_retry 准备 lifecycle._insert_admission.side_effect 场景数据
    lifecycle._insert_admission.side_effect = error
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 non_deadlock_errors_and_cancellation_do_not_retry 通过
    with pytest.raises(type(error)) as caught:
        # 等待 lifecycle.admit 完成 test_non_deadlock_errors_and_cancellation_do_not_retry 此阶段的边界操作
        await lifecycle.admit(command)
    # 核对 caught.value、error 满足 non_deadlock_errors_and_cancellation_do_not_retry 的预期契约
    assert caught.value is error
    # 核对 events、len、sessions 满足 non_deadlock_errors_and_cancellation_do_not_retry 的预期契约
    assert len(sessions) == 1 and events == ["begin:0", "rollback:0", "close:0"]


async def test_cancellation_during_backoff_never_opens_retry_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cancellable pause runs after rollback and before any new transaction."""
    # 为 cancellation_during_backoff_never_opens_retry_session 准备 (lifecycle, command, sessions, events) 场景数据
    lifecycle, command, sessions, events = lifecycle_case(monkeypatch)
    # 为 cancellation_during_backoff_never_opens_retry_session 准备 lifecycle._insert_admission.side_effect 场景数据
    lifecycle._insert_admission.side_effect = database_error()
    # 为 cancellation_during_backoff_never_opens_retry_session 准备 sleeping 场景数据
    sleeping = asyncio.Event()

    async def pause(_seconds: float) -> None:
        """Suspend only the admission module's retry delay."""
        # 核对 events 满足 pause 的预期契约
        assert events == ["begin:0", "rollback:0", "close:0"]
        # 调用 sleeping.set 完成 pause 此阶段的边界操作
        sleeping.set()
        # 等待 asyncio.Event(…).wait 完成 pause 此阶段的边界操作
        await asyncio.Event().wait()

    # Substitute the module binding, preserving pytest and asyncio's own scheduler.
    monkeypatch.setattr(module, "asyncio", SimpleNamespace(sleep=pause))
    # 为 cancellation_during_backoff_never_opens_retry_session 准备 task 场景数据
    task = asyncio.create_task(lifecycle.admit(command))
    # 等待 asyncio.wait_for 完成 test_cancellation_during_backoff_never_opens_retry_session 此阶段的边界操作
    await asyncio.wait_for(sleeping.wait(), 1)
    # 调用 task.cancel 完成 test_cancellation_during_backoff_never_opens_retry_session 此阶段的边界操作
    task.cancel()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancellation_during_backoff_never_opens_retry_session 通过
    with pytest.raises(asyncio.CancelledError):
        # 求值 await task
        await task
    # 核对 len、sessions 满足 cancellation_during_backoff_never_opens_retry_session 的预期契约
    assert len(sessions) == 1


async def test_replay_uses_fresh_locked_state_after_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Discovery must not retain a snapshot or authorize replay of a changed payload."""
    # Restore the real replay path while retaining observable session ownership.
    lifecycle, command, sessions, _events = lifecycle_case(monkeypatch)
    # 为 replay_uses_fresh_locked_state_after_discovery 准备 lifecycle._replay_admission 场景数据
    lifecycle._replay_admission = module.SqlAlchemyGatewayLifecycle._replay_admission.__get__(lifecycle)
    # 为 replay_uses_fresh_locked_state_after_discovery 准备 command.identity 场景数据
    command.identity = SimpleNamespace(
        client_idempotency_key="idem",
        enterprise_id=1,
        access_key_id=40,
        client_type="openai_chat",
        payload_hash="a" * 64,
    )
    # 为 replay_uses_fresh_locked_state_after_discovery 准备 query 场景数据
    query = AsyncMock(
        side_effect=[
            Mock(scalar_one_or_none=lambda: SimpleNamespace(id=12, request_payload_hash="a" * 64)),
            Mock(scalar_one_or_none=lambda: SimpleNamespace(id=12, request_payload_hash="b" * 64)),
        ]
    )
    # 为 replay_uses_fresh_locked_state_after_discovery 准备 original 场景数据
    original = module.SqlAlchemyGatewayLifecycle._idempotent_request

    async def lookup(session: Any, command: Any, *, request_pk: int | None = None) -> Any:
        """Run the real idempotency predicate and payload validation."""
        # 为 lookup 准备 session.execute 场景数据
        session.execute = query
        # 将 original、lifecycle、session、command、request_pk 交还调用方，作为 lookup 的处理结果
        return await original(lifecycle, session, command, request_pk=request_pk)

    # 为 replay_uses_fresh_locked_state_after_discovery 准备 lifecycle._idempotent_request 场景数据
    lifecycle._idempotent_request = lookup
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 replay_uses_fresh_locked_state_after_discovery 通过
    with pytest.raises(GatewayStateError, match="idempotency_payload_conflict"):
        # 等待 lifecycle.admit 完成 test_replay_uses_fresh_locked_state_after_discovery 此阶段的边界操作
        await lifecycle.admit(command)
    # 核对 len、sessions 满足 replay_uses_fresh_locked_state_after_discovery 的预期契约
    assert len(sessions) == 2
    # 核对 _events 满足 replay_uses_fresh_locked_state_after_discovery 的预期契约
    assert _events == ["close:0", "begin:1", "rollback:1", "close:1"]
    # 核对 replay_uses_fresh_locked_state_after_discovery 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._insert_admission.assert_not_awaited()


@pytest.mark.parametrize(
    "key", ["uq_gateway_requests_client_idempotency", "gateway_requests.uq_gateway_requests_client_idempotency"]
)
async def test_duplicate_replays_only_after_failed_insert_exits(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """The winning identity is read only after the failed insertion releases all locks."""
    # Server constraint names may be table-qualified; duplicate values are not classification evidence.
    lifecycle, command, _sessions, events = lifecycle_case(monkeypatch)
    # 为 duplicate_replays_only_after_failed_insert_exits 准备 lifecycle._insert_admission.side_effect 场景数据
    lifecycle._insert_admission.side_effect = IntegrityError(
        "insert", {}, DriverError(1062, f"Duplicate entry 'private' for key '{key}'")
    )

    async def replay(_command: Any) -> Any:
        """Assert that no failed write session survives into winner discovery."""
        # 依据 events 区分处理路径，保证 replay 只执行适用分支
        if events:
            # 核对 events 满足 replay 的预期契约
            assert events == ["begin:0", "rollback:0", "close:0"]
            # 将 此分支约定的值 交还调用方，作为 replay 的处理结果
            return "winner"
        # 将 此分支约定的值 交还调用方，作为 replay 的处理结果
        return None

    # 为 duplicate_replays_only_after_failed_insert_exits 准备 lifecycle._replay_admission 场景数据
    lifecycle._replay_admission = replay
    # 核对 lifecycle.admit、command 满足 duplicate_replays_only_after_failed_insert_exits 的预期契约
    assert await lifecycle.admit(command) == ("winner", True)


@pytest.mark.parametrize(
    "code,detail",
    [
        (1452, "foreign key failure"),
        (1062, "Duplicate entry 'x' for key 'uq_gateway_requests_request_id'"),
        (1062, "Duplicate entry 'uq_gateway_requests_client_idempotency' for key 'PRIMARY'"),
    ],
)
async def test_other_integrity_failures_cannot_replay(monkeypatch: pytest.MonkeyPatch, code: int, detail: str) -> None:
    """An unrelated uniqueness/FK failure is never hidden by a concurrent idempotent row."""
    # 为 other_integrity_failures_cannot_replay 准备 (lifecycle, command, _sessions, _events) 场景数据
    lifecycle, command, _sessions, _events = lifecycle_case(monkeypatch)
    # A replayable record appearing later cannot convert this unrelated failure into success.
    lifecycle._replay_admission.side_effect = [None, "unrelated winner"]
    # 为 other_integrity_failures_cannot_replay 准备 lifecycle._insert_admission.side_effect 场景数据
    lifecycle._insert_admission.side_effect = IntegrityError("insert", {}, DriverError(code, detail))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 other_integrity_failures_cannot_replay 通过
    with pytest.raises(GatewayStateError, match="gateway_admission_integrity_conflict"):
        # 等待 lifecycle.admit 完成 test_other_integrity_failures_cannot_replay 此阶段的边界操作
        await lifecycle.admit(command)
    # 核对 other_integrity_failures_cannot_replay 的调用或失败契约，防止仅返回成功而漏验副作用
    lifecycle._replay_admission.assert_awaited_once_with(command)
