"""Environment-driven administrator bootstrap, idempotency and initialization locking."""

# 模块说明：实现 test_bootstrap_service 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_bootstrap_service 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 test_bootstrap_service 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 Any 依赖，使 test_bootstrap_service 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock, MagicMock 依赖，使 test_bootstrap_service 使用标准接口完成其职责
from unittest.mock import AsyncMock, MagicMock

# 装配 pytest 依赖，使 test_bootstrap_service 使用标准接口完成其职责
import pytest

# 装配 check_password_hash 依赖，使 test_bootstrap_service 使用标准接口完成其职责
from werkzeug.security import check_password_hash

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import bootstrap_service


# 业务意图：Build a synchronous SQLAlchemy result returned by an async execute.
def _result(*, scalar: int | None = None, row: dict[str, Any] | None = None) -> MagicMock:
    """Build a synchronous SQLAlchemy result returned by an async execute."""
    # 调用 MagicMock 获取 result，供后续业务分支继续处理。
    result = MagicMock()
    # 准备 result.scalar_one_or_none.return_value，作为当前流程的中间状态或输出数据。
    result.scalar_one_or_none.return_value = scalar
    # 准备 result.mappings.return_value.one_or_none.return_value，作为当前流程的中间状态或输出数据。
    result.mappings.return_value.one_or_none.return_value = row
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return result


# 业务意图：Use the configured login without reserved email/employee identities or extra users.
async def test_custom_admin_is_created_with_hashed_environment_password() -> None:
    """Use the configured login without reserved email/employee identities or extra users."""
    # 调用 AsyncMock 获取 connection，供后续业务分支继续处理。
    connection = AsyncMock()
    # 准备 connection.execute.side_effect，作为当前流程的中间状态或输出数据。
    connection.execute.side_effect = [_result(), _result(), _result()]
    # 准备 password，作为当前流程的中间状态或输出数据。
    password = "ConfiguredPassword123"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await bootstrap_service._ensure_admin(connection, "platform_owner", password)
    # 准备 lookup，作为当前流程的中间状态或输出数据。
    lookup = connection.execute.call_args_list[1].args[0].compile().params
    # 保证内部不变量成立，避免无效状态继续传播。
    assert lookup["username_1"] == "platform_owner"
    # 准备 values，作为当前流程的中间状态或输出数据。
    values = connection.execute.call_args_list[2].args[0].compile().params
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values["username"] == "platform_owner" and values["role"] == "admin"
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values["is_active"] is True
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values["enterprise_id"] is None and values["department_id"] is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values.get("email") is None and values.get("employee_no") is None
    # 保证内部不变量成立，避免无效状态继续传播。
    assert values["password_hash"] != password
    # 保证内部不变量成立，避免无效状态继续传播。
    assert check_password_hash(values["password_hash"], password)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert connection.execute.call_count == 3


# 业务意图：Restart is a no-op even with changed or missing env values.
@pytest.mark.parametrize("username,password", [(None, None), ("different_admin", "NewPassword123")])
async def test_existing_active_admin_is_never_renamed_or_reset(username: str | None, password: str | None) -> None:
    """Restart is a no-op even with changed or missing env values."""
    # 调用 AsyncMock 获取 connection，供后续业务分支继续处理。
    connection = AsyncMock()
    # 调用 _result 获取 connection.execute.return_value，供后续业务分支继续处理。
    connection.execute.return_value = _result(scalar=42)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert not await bootstrap_service._ensure_admin(connection, username, password)
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    connection.execute.assert_awaited_once()
    # 调用 str 获取 query，供后续业务分支继续处理。
    query = str(connection.execute.call_args.args[0])
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "users.role" in query and "users.is_active" in query and "users.deleted_at IS NULL" in query
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "users.username" not in query


# 业务意图：Reject invalid credentials without persisting users or exposing the password.
@pytest.mark.parametrize(
    "username,password,field",
    [
        (None, "StrongPass123", "INIT_ADMIN_USERNAME"),
        ("", "StrongPass123", "INIT_ADMIN_USERNAME"),
        ("   ", "StrongPass123", "INIT_ADMIN_USERNAME"),
        ("owner", None, "INIT_ADMIN_PASSWORD"),
        ("owner", "", "INIT_ADMIN_PASSWORD"),
        (" owner", "StrongPass123", "INIT_ADMIN_USERNAME"),
        ("owner ", "StrongPass123", "INIT_ADMIN_USERNAME"),
        ("x" * 51, "StrongPass123", "INIT_ADMIN_USERNAME"),
        ("owner", "Short1", "INIT_ADMIN_PASSWORD"),
        ("owner", "lowercase123", "INIT_ADMIN_PASSWORD"),
        ("owner", "UPPERCASE123", "INIT_ADMIN_PASSWORD"),
        ("owner", "NoDigitsHere", "INIT_ADMIN_PASSWORD"),
    ],
)
async def test_invalid_bootstrap_config_fails_before_writes(
    username: str | None, password: str | None, field: str
) -> None:
    """Reject invalid credentials without persisting users or exposing the password."""
    # 调用 AsyncMock 获取 connection，供后续业务分支继续处理。
    connection = AsyncMock()
    # 调用 _result 获取 connection.execute.return_value，供后续业务分支继续处理。
    connection.execute.return_value = _result()
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(bootstrap_service.BootstrapError, match=field) as error:
        # 调用 _ensure_admin 完成当前阶段的外部交互或状态处理。
        await bootstrap_service._ensure_admin(connection, username, password)
    # 根据 password 选择对应业务分支。
    if password:
        # 保证内部不变量成立，避免无效状态继续传播。
        assert password not in str(error.value)
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    connection.execute.assert_awaited_once()


# 业务意图：A conflict must never turn a business user into a system administrator.
async def test_username_owned_by_non_admin_is_not_promoted() -> None:
    """A conflict must never turn a business user into a system administrator."""
    # 调用 AsyncMock 获取 connection，供后续业务分支继续处理。
    connection = AsyncMock()
    # 准备 connection.execute.side_effect，作为当前流程的中间状态或输出数据。
    connection.execute.side_effect = [_result(), _result(row={"id": 7, "role": "employee"})]
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with pytest.raises(bootstrap_service.BootstrapError, match="already exists"):
        # 调用 _ensure_admin 完成当前阶段的外部交互或状态处理。
        await bootstrap_service._ensure_admin(connection, "taken_login", "StrongPass123")
    # 保证内部不变量成立，避免无效状态继续传播。
    assert connection.execute.call_count == 2


# Existing disabled credentials require a separate recovery action, never bootstrap mutation.
async def test_disabled_configured_admin_is_not_reset_or_reactivated() -> None:
    """Bootstrap preserves an existing disabled account and its credentials."""
    # Return no active admin followed by the existing disabled identity.
    connection = AsyncMock()
    # 为 disabled_configured_admin_is_not_reset_or_reactivated 准备 connection.execute.side_effect 场景数据
    connection.execute.side_effect = [_result(), _result(row={"id": 7, "role": "admin"})]
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 disabled_configured_admin_is_not_reset_or_reactivated 通过
    with pytest.raises(bootstrap_service.BootstrapError, match="never resets credentials"):
        # 等待 bootstrap_service._ensure_admin 完成 test_disabled_configured_admin_is_not_reset_or_reactivated 此阶段的边界操作
        await bootstrap_service._ensure_admin(connection, "platform_owner", "StrongPass123")
    # Both operations are reads; no UPDATE/INSERT resets passwords, lockout or deletion state.
    assert connection.execute.call_count == 2
    # 核对 all、str(…).lstrip(…).startswith、call、connection.execute.call_arg… 满足 disabled_configured_admin_is_not_reset_or…
    assert all(str(call.args[0]).lstrip().startswith("SELECT") for call in connection.execute.call_args_list)


# 业务意图：Initialize only the configured admin under the lock; always release owned resources.
@pytest.mark.parametrize("lock_granted,bootstrap_fails", [(True, False), (True, True), (False, False)])
async def test_initialization_lock_transaction_and_cleanup(
    monkeypatch: pytest.MonkeyPatch, lock_granted: bool, bootstrap_fails: bool
) -> None:
    """Initialize only the configured admin under the lock; always release owned resources."""
    # 准备 events，作为当前流程的中间状态或输出数据。
    events: list[str] = []
    # 调用 AsyncMock 获取 connection，供后续业务分支继续处理。
    connection = AsyncMock()
    # 调用 _result 获取 connection.execute.return_value，供后续业务分支继续处理。
    connection.execute.return_value = _result(scalar=int(lock_granted))

    # 业务意图：Record transaction completion or rollback after initialization failure.
    @asynccontextmanager
    async def transaction() -> AsyncIterator[None]:
        """Record transaction completion or rollback after initialization failure."""
        # 调用 append 完成当前阶段的外部交互或状态处理。
        events.append("begin")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield
        # 捕获当前阶段的失败并按统一错误语义向上层传递。
        except bootstrap_service.BootstrapError:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            events.append("rollback")
            # 显式终止当前流程并向上层传递可识别的错误。
            raise
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        else:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            events.append("commit")

    # 调用 MagicMock 获取 connection.begin，供后续业务分支继续处理。
    connection.begin = MagicMock(side_effect=transaction)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(bootstrap_service, "engine", MagicMock(connect=AsyncMock(return_value=connection)))
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(bootstrap_service.settings, "INIT_ADMIN_USERNAME", "configured_owner")
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(bootstrap_service.settings, "INIT_ADMIN_PASSWORD", "StrongPass123")
    # 调用 setenv 完成当前阶段的外部交互或状态处理。
    monkeypatch.setenv("INIT_USER_PASSWORD", "ObsoleteDemoPassword123")
    # 调用 AsyncMock 获取 initialize，供后续业务分支继续处理。
    initialize = AsyncMock(side_effect=bootstrap_service.BootstrapError("invalid") if bootstrap_fails else None)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(bootstrap_service, "_ensure_admin", initialize)
    # 根据 not lock_granted or bootstrap_fails 选择对应业务分支。
    if not lock_granted or bootstrap_fails:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        with pytest.raises(bootstrap_service.BootstrapError):
            # 调用 initialize_users 完成当前阶段的外部交互或状态处理。
            await bootstrap_service.initialize_users()
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 initialize_users 完成当前阶段的外部交互或状态处理。
        await bootstrap_service.initialize_users()
    # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
    connection.close.assert_awaited_once()
    # 根据 lock_granted 选择对应业务分支。
    if lock_granted:
        # 调用 assert_awaited_once_with 完成当前阶段的外部交互或状态处理。
        initialize.assert_awaited_once_with(connection, "configured_owner", "StrongPass123")
        # 保证内部不变量成立，避免无效状态继续传播。
        assert events == ["begin", "rollback" if bootstrap_fails else "commit"]
        # 保证内部不变量成立，避免无效状态继续传播。
        assert "RELEASE_LOCK" in str(connection.execute.call_args.args[0])
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    else:
        # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
        initialize.assert_not_awaited()
        # 调用 assert_not_called 完成当前阶段的外部交互或状态处理。
        connection.begin.assert_not_called()
        # 调用 assert_awaited_once 完成当前阶段的外部交互或状态处理。
        connection.execute.assert_awaited_once()
