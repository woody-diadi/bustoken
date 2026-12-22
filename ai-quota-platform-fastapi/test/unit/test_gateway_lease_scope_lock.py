"""Lease locks must use the full supply-scope unique key without changing lock order."""

# Compile the production query for MySQL and execute its identity predicates with local SQLite.
from typing import Any

# 装配 pytest 依赖，使 test_gateway_lease_scope_lock 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import create_engine

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.dialects import mysql

# 复用真实实现 app.domains.accounting.gateway_sql，避免在本模块复制其规则
from app.domains.accounting.gateway_sql import SqlAlchemyProviderAttemptPort, _attempt_lease_query

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import AccountLease

# 复用真实实现 test.unit.test_be08_gateway_sql_port，避免在本模块复制其规则
from test.unit.test_be08_gateway_sql_port import NOW, _Factory, _liabilities, _open_cycle, _request, _Result, _Session


@pytest.mark.parametrize("supply_scope", ["enterprise:7", "system"])
def test_lease_identity_uses_authenticated_attempt_supply_scope(supply_scope: str) -> None:
    """A tenant may use system supply, but cannot select another tenant's matching request."""
    # Minimal local tables isolate the query's actual identity semantics from other business fixtures.
    engine = create_engine("sqlite://")
    # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
    with engine.begin() as connection:
        # 调用 connection.exec_driver_sql 完成 test_lease_identity_uses_authenticated_attempt_supply_scope 此阶段的边界操作
        connection.exec_driver_sql(
            "CREATE TABLE provider_attempts (enterprise_id INTEGER, request_id TEXT, "
            "attempt_no INTEGER, account_scope_key TEXT)"
        )
        # 调用 connection.exec_driver_sql 完成 test_lease_identity_uses_authenticated_attempt_supply_scope 此阶段的边界操作
        connection.exec_driver_sql(
            "CREATE TABLE account_leases (id INTEGER, scope_key TEXT, request_id TEXT, attempt_no INTEGER)"
        )
        # 调用 connection.exec_driver_sql 完成 test_lease_identity_uses_authenticated_attempt_supply_scope 此阶段的边界操作
        connection.exec_driver_sql(
            "INSERT INTO provider_attempts VALUES (7, 'same-request', 1, ?), (8, 'same-request', 1, 'enterprise:8')",
            (supply_scope,),
        )
        # 调用 connection.exec_driver_sql 完成 test_lease_identity_uses_authenticated_attempt_supply_scope 此阶段的边界操作
        connection.exec_driver_sql(
            "INSERT INTO account_leases VALUES (1, ?, 'same-request', 1), "
            "(2, 'enterprise:8', 'same-request', 1), (3, ?, 'same-request', 2)",
            (supply_scope, supply_scope),
        )
        # Both tenant and attempt identities must match; a missing binding must never widen the lease query.
        assert connection.scalar(_attempt_lease_query(7, "same-request", 1).with_only_columns(AccountLease.id)) == 1
        # 核对 connection.scalar、_attempt_lease_query(…).with_only_columns、Acco… 满足 lease_identity_uses_authenticated_att…
        assert connection.scalar(_attempt_lease_query(8, "same-request", 1).with_only_columns(AccountLease.id)) == 2
        # 核对 connection.scalar、_attempt_lease_query(…).with_only_columns、Acco… 满足 lease_identity_uses_authenticated_att…
        assert connection.scalar(_attempt_lease_query(9, "same-request", 1).with_only_columns(AccountLease.id)) is None
        # 核对 connection.scalar、_attempt_lease_query(…).with_only_columns、Acco… 满足 lease_identity_uses_authenticated_att…
        assert connection.scalar(_attempt_lease_query(7, "same-request", 2).with_only_columns(AccountLease.id)) is None
    # 完成 engine.dispose 的资源收尾，避免 test_lease_identity_uses_authenticated_attempt_supply_scope 结束后继续占用该资源
    engine.dispose()


def test_mysql_lease_lock_has_full_unique_key_and_no_nested_attempt_lock() -> None:
    """MySQL must lock the lease after resolving its immutable binding without an inner lock."""
    # Literal synthetic identifiers make all unique-key equality predicates visible in compiled SQL.
    sql = str(
        _attempt_lease_query(7, "same-request", 1).compile(
            dialect=mysql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )
    # 核对 sql 满足 mysql_lease_lock_has_full_unique_key_and_no_nested_attempt_lock 的预期契约
    assert "account_leases.scope_key = (SELECT provider_attempts.account_scope_key" in sql
    # 核对 sql 满足 mysql_lease_lock_has_full_unique_key_and_no_nested_attempt_lock 的预期契约
    assert "provider_attempts.enterprise_id = 7" in sql
    # 核对 sql 满足 mysql_lease_lock_has_full_unique_key_and_no_nested_attempt_lock 的预期契约
    assert "provider_attempts.request_id = 'same-request'" in sql
    # 核对 sql 满足 mysql_lease_lock_has_full_unique_key_and_no_nested_attempt_lock 的预期契约
    assert "provider_attempts.attempt_no = 1" in sql
    # 核对 sql 满足 mysql_lease_lock_has_full_unique_key_and_no_nested_attempt_lock 的预期契约
    assert "account_leases.request_id = 'same-request'" in sql
    # 核对 sql 满足 mysql_lease_lock_has_full_unique_key_and_no_nested_attempt_lock 的预期契约
    assert "account_leases.attempt_no = 1" in sql
    # An added nested FOR UPDATE would invert the established lease-before-attempt ordering.
    assert sql.count("FOR UPDATE") == 1 and sql.endswith("FOR UPDATE")


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["mark_dispatching", "heartbeat"])
async def test_dispatch_and_heartbeat_use_scoped_lease_lock(operation: str) -> None:
    """Exercise both lifecycle methods and capture the lock they actually execute."""
    # Existing liability fixtures cover state transitions; this regression inspects the executed SQL boundary.
    quota, cap, window, lease, attempt = _liabilities(
        attempt_status="dispatching" if operation == "heartbeat" else "prepared"
    )

    class RecordingSession(_Session):
        """Record real SQLAlchemy statements while supplying deterministic liabilities."""

        # 定义异步函数 execute，接收 self, statement
        async def execute(self, statement: Any) -> Any:
            # Recording does not alter result order, so moving the attempt lock would fail existing fixtures.
            statements.append(str(statement.compile(dialect=mysql.dialect())))
            # 将 super(…).execute、statement、super 交还调用方，作为 execute 的处理结果
            return await super().execute(statement)

    # Preserve request, quota, cap, projection, window, lease, attempt order exactly.
    statements: list[str] = []
    # 为 dispatch_and_heartbeat_use_scoped_lease_lock 准备 session 场景数据
    session = RecordingSession(
        [
            _Result(value=_request()),
            _Result(value=quota),
            _Result(values=[cap]),
            _Result(value=object()),
            _Result(values=[window]),
            _Result(value=lease),
            _Result(value=attempt),
            _Result(value=_open_cycle()),
        ]
    )
    # 为 dispatch_and_heartbeat_use_scoped_lease_lock 准备 port 场景数据
    port = SqlAlchemyProviderAttemptPort(_Factory(session))

    # 装配 AsyncMock 依赖，使 test_dispatch_and_heartbeat_use_scoped_lease_lock 使用标准接口完成其职责
    from unittest.mock import AsyncMock
    port._validate_prepared_source = AsyncMock()  # Revocation has separate real-MySQL fence coverage.
    # 等待 getattr(…) 完成 test_dispatch_and_heartbeat_use_scoped_lease_lock 此阶段的边界操作
    await getattr(port, operation)(enterprise_id=7, request_id="req-1", attempt_no=1, at=NOW)
    # Both actual callers must lock the complete lease identity; helper-only coverage would miss a forgotten call site.
    lease_sql = next(sql for sql in statements if "FROM account_leases" in sql)
    # 核对 lease_sql 满足 dispatch_and_heartbeat_use_scoped_lease_lock 的预期契约
    assert "account_leases.scope_key = (SELECT provider_attempts.account_scope_key" in lease_sql
    # 核对 lease_sql.endswith 满足 dispatch_and_heartbeat_use_scoped_lease_lock 的预期契约
    assert lease_sql.endswith("FOR UPDATE")
