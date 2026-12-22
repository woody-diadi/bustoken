"""Cancellation preserves outcomes; engine disposal preserves ordering and failure semantics."""

# Isolated doubles validate synchronous boundaries without importing global application engines.
import asyncio

# 装配 SimpleNamespace 依赖，使 test_database_cleanup 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any, cast 依赖，使 test_database_cleanup 使用标准接口完成其职责
from typing import Any, cast

# 装配 Mock 依赖，使 test_database_cleanup 使用标准接口完成其职责
from unittest.mock import Mock

# 装配 pytest 依赖，使 test_database_cleanup 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.pool import PoolProxiedConnection

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.core.database_cleanup，避免在本模块复制其规则
from app.core.database_cleanup import dispose_database_engines, install_database_cancellation_cleanup


@pytest.mark.parametrize("boundary", ["do_commit", "do_rollback"])
@pytest.mark.parametrize("failure", [None, "cancel", "ordinary"])
def test_cancel_boundary_preserves_outcomes(boundary: str, failure: str | None) -> None:
    """Only cancellation closes and invalidates, and never becomes apparent success."""
    # The public proxy interface is enough; no test modifies SQLAlchemy's pool counters.
    connection = Mock(spec=PoolProxiedConnection)
    # 为 cancel_boundary_preserves_outcomes 准备 connection.driver_connection 场景数据
    connection.driver_connection = SimpleNamespace(close=Mock())
    # 为 cancel_boundary_preserves_outcomes 准备 connection.is_valid 场景数据
    connection.is_valid = True
    # 为 cancel_boundary_preserves_outcomes 准备 error 场景数据
    error = asyncio.CancelledError("original") if failure == "cancel" else RuntimeError("original")
    # 为 cancel_boundary_preserves_outcomes 准备 operation 场景数据
    operation = Mock(side_effect=error if failure else None)
    # 为 cancel_boundary_preserves_outcomes 准备 dialect 场景数据
    dialect = SimpleNamespace(name="mysql", driver="aiomysql", do_commit=operation, do_rollback=operation)
    # 为 cancel_boundary_preserves_outcomes 准备 engine 场景数据
    engine = cast(AsyncEngine, SimpleNamespace(sync_engine=SimpleNamespace(dialect=dialect)))
    # 调用 install_database_cancellation_cleanup 完成 test_cancel_boundary_preserves_outcomes 此阶段的边界操作
    install_database_cancellation_cleanup(engine)
    # Exact exception identity matters because callers must retain cancellation/unknown-commit semantics.
    if failure:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancel_boundary_preserves_outcomes 通过
        with pytest.raises(type(error)) as caught:
            # 调用 getattr(…) 完成 test_cancel_boundary_preserves_outcomes 此阶段的边界操作
            getattr(dialect, boundary)(connection)
        # 核对 caught.value、error 满足 cancel_boundary_preserves_outcomes 的预期契约
        assert caught.value is error
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 调用 getattr(…) 完成 test_cancel_boundary_preserves_outcomes 此阶段的边界操作
        getattr(dialect, boundary)(connection)
    # 核对 cancel_boundary_preserves_outcomes 的调用或失败契约，防止仅返回成功而漏验副作用
    operation.assert_called_once_with(connection)
    # 核对 connection.driver_connection.close.call_count、failure 满足 cancel_boundary_preserves_outcomes 的预期契约
    assert connection.driver_connection.close.call_count == (failure == "cancel")
    # 核对 connection.invalidate.call_count、failure 满足 cancel_boundary_preserves_outcomes 的预期契约
    assert connection.invalidate.call_count == (failure == "cancel")


async def test_other_dialects_keep_existing_cleanup() -> None:
    """SQLite engines retain their own cancellation implementation."""
    # Driver-specific installation must not change unit-test or future alternate-dialect behavior.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # 为 other_dialects_keep_existing_cleanup 准备 dialect 场景数据
    dialect = engine.sync_engine.dialect
    # 为 other_dialects_keep_existing_cleanup 准备 original 场景数据
    original = (dialect.do_commit, dialect.do_rollback, dialect.do_terminate)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 install_database_cancellation_cleanup 完成 test_other_dialects_keep_existing_cleanup 此阶段的边界操作
        install_database_cancellation_cleanup(engine)
        # 核对 original、dialect.do_commit、dialect.do_rollback、dialect.do_termin… 满足 other_dialects_keep_existing_cleanup …
        assert (dialect.do_commit, dialect.do_rollback, dialect.do_terminate) == original
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_other_dialects_keep_existing_cleanup 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.parametrize("audit_kind", ["none", "alias", "distinct"])
@pytest.mark.parametrize("failure", ["none", "audit", "main", "both", "cancel_audit"])
async def test_dispose_preserves_order_and_last_failure(audit_kind: str, failure: str) -> None:
    """Attempt main cleanup even after audit failure without aggregating or swallowing errors."""
    # Two precise failures distinguish the existing nested-finally exception precedence.
    calls: list[str] = []
    # 为 dispose_preserves_order_and_last_failure 准备 audit_error 场景数据
    audit_error = asyncio.CancelledError() if failure == "cancel_audit" else RuntimeError("audit")
    # 为 dispose_preserves_order_and_last_failure 准备 main_error 场景数据
    main_error = RuntimeError("main")

    async def dispose_main() -> None:
        """Record main disposal and optionally reproduce its failure."""
        # Main is always attempted once, including alias and prior-failure paths.
        calls.append("main")
        # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
        if failure in {"main", "both"}:
            # 终止 dispose_main 此条失败路径，将异常交给调用方决定后续处理
            raise main_error

    async def dispose_audit() -> None:
        """Record audit disposal and optionally reproduce its failure."""
        # Audit's error must not prevent the main pool's release attempt.
        calls.append("audit")
        # 用 failure 守住此处前置约束，不满足合法路径时立即拒绝继续
        if failure in {"audit", "both", "cancel_audit"}:
            # 终止 dispose_audit 此条失败路径，将异常交给调用方决定后续处理
            raise audit_error

    # 为 dispose_preserves_order_and_last_failure 准备 main 场景数据
    main = cast(AsyncEngine, SimpleNamespace(dispose=dispose_main))
    # 为 dispose_preserves_order_and_last_failure 准备 audit 场景数据
    audit = cast(AsyncEngine, SimpleNamespace(dispose=dispose_audit))
    # 为 dispose_preserves_order_and_last_failure 准备 selected 场景数据
    selected = None if audit_kind == "none" else main if audit_kind == "alias" else audit
    # 为 dispose_preserves_order_and_last_failure 准备 expected 场景数据
    expected: BaseException | None = main_error if failure in {"main", "both"} else None
    # 依据 expected、audit_kind、failure 区分处理路径，保证 test_dispose_preserves_order_and_last_failure 只执行适用分支
    if expected is None and audit_kind == "distinct" and failure in {"audit", "cancel_audit"}:
        # 为 dispose_preserves_order_and_last_failure 准备 expected 场景数据
        expected = audit_error
    # Preserve the last raised object, including BaseException cancellation from the audit cleanup.
    if expected is not None:
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 dispose_preserves_order_and_last_failure 通过
        with pytest.raises(type(expected)) as caught:
            # 等待 dispose_database_engines 完成 test_dispose_preserves_order_and_last_failure 此阶段的边界操作
            await dispose_database_engines(main, selected)
        # 核对 caught.value、expected 满足 dispose_preserves_order_and_last_failure 的预期契约
        assert caught.value is expected
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 dispose_database_engines 完成 test_dispose_preserves_order_and_last_failure 此阶段的边界操作
        await dispose_database_engines(main, selected)
    # 核对 calls、audit_kind 满足 dispose_preserves_order_and_last_failure 的预期契约
    assert calls == (["audit", "main"] if audit_kind == "distinct" else ["main"])


@pytest.mark.parametrize("role,separate", [("gateway", True), ("gateway", False), ("poller", True), ("poller", False)])
def test_budget_matches_actual_pool_ownership(role: str, separate: bool) -> None:
    """Shared budget resolution preserves explicit audit reservations and Poller independence."""
    # A reservation larger than the original resident size exercises shrinking main's resident count.
    environment: dict[str, Any] = {"_env_file": None}
    # 为 budget_matches_actual_pool_ownership 准备 config 场景数据
    config = Settings(
        **environment,
        DB_POOL_SIZE=2,
        DB_MAX_OVERFLOW=4,
        GATEWAY_DB_POOL_SIZE=2,
        GATEWAY_DB_MAX_OVERFLOW=4,
        REQUEST_AUDIT_DB_POOL_SIZE=4,
        POLLER_DB_POOL_SIZE=3,
        POLLER_DB_MAX_OVERFLOW=2,
    )
    # 为 budget_matches_actual_pool_ownership 准备 budget 场景数据
    budget = config.database_pool_budget(role, separate_audit=separate)
    # 为 budget_matches_actual_pool_ownership 准备 expected 场景数据
    expected: tuple[int, int, int] = (3, 2, 0) if role == "poller" else (2, 0, 4) if separate else (2, 4, 0)
    # 核对 expected、budget.main_size、budget.main_overflow、budget.audit_size 满足 budget_matches_actual_pool_ownership 的预期契约
    assert (budget.main_size, budget.main_overflow, budget.audit_size) == expected
    # 核对 budget.total、role 满足 budget_matches_actual_pool_ownership 的预期契约
    assert budget.total == (5 if role == "poller" else 6)


# 验证 licensing_pool_disposal_handles_failure_and_aliases 场景，使用独立测试输入和断言
@pytest.mark.parametrize("failure", [False, True])
@pytest.mark.parametrize("alias", ["none", "main", "audit"])
async def test_licensing_pool_disposal_handles_failure_and_aliases(failure: bool, alias: str) -> None:
    # 为 licensing_pool_disposal_handles_failure_and_aliases 准备 calls 场景数据
    calls = []

    # 定义函数 engine，接收 name
    def engine(name):
        # 定义异步函数 dispose，封装此处处理步骤
        async def dispose():
            # 通过 calls.append 维护 dispose 的阶段集合，使后续成员处理基于最新状态
            calls.append(name)
            # 用 failure、name 守住此处前置约束，不满足合法路径时立即拒绝继续
            if failure and name == "licensing":
                # 终止 dispose 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("licensing")

        # 将 SimpleNamespace、dispose 交还调用方，作为 engine 的处理结果
        return SimpleNamespace(dispose=dispose)

    # 按此处筛选与映射规则准备 (main, audit, licensing)，限定后续处理的数据范围
    main, audit, licensing = (engine(name) for name in ("main", "audit", "licensing"))
    # 为 licensing_pool_disposal_handles_failure_and_aliases 准备 selected 场景数据
    selected = main if alias == "main" else audit if alias == "audit" else licensing
    # 依据 failure、alias 区分处理路径，保证 test_licensing_pool_disposal_handles_failure_and_aliases 只执行适用分支
    if failure and alias == "none":
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 licensing_pool_disposal_handles_failure_and_aliases 通过
        with pytest.raises(RuntimeError, match="licensing"):
            # 等待 dispose_database_engines 完成 test_licensing_pool_disposal_handles_failure_and_aliases 此阶段的边界操作
            await dispose_database_engines(main, audit, selected)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 等待 dispose_database_engines 完成 test_licensing_pool_disposal_handles_failure_and_aliases 此阶段的边界操作
        await dispose_database_engines(main, audit, selected)
    # 核对 calls、alias 满足 licensing_pool_disposal_handles_failure_and_aliases 的预期契约
    assert calls == (["licensing"] if alias == "none" else []) + ["audit", "main"]
