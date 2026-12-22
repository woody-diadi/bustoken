"""Rejected role escalation leaves the persisted user and audit log untouched."""

# 模块说明：实现 test_user_role_persistence 的职责、边界和可观察行为。

# Audit calls are observable while the user update and persistence remain real.
from unittest.mock import AsyncMock

# Use an isolated SQL engine to verify the database state after a rejected request.
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# Only the tables required by the real user-management boundary are installed.
from app.domains.base import Base

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department

# 复用真实实现 app.domains.platform.api，避免在本模块复制其规则
from app.domains.platform.api import users as api

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.role，避免在本模块复制其规则
from app.domains.platform.models.role import Role

# 复用真实实现 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import UserUpdateRequest


# 业务意图：Use the actual update boundary and reread the role from a fresh session.
@pytest.mark.asyncio
async def test_enterprise_owner_cannot_persist_system_admin_role(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the actual update boundary and reread the role from a fresh session."""
    # Keep the escalation attempt in a disposable database with no production connection.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    # 业务意图：Supply the release schema's string-length function for SQLite.
    @event.listens_for(engine.sync_engine, "connect")
    def sqlite_functions(connection, _record):
        """Supply the release schema's string-length function for SQLite."""
        # Preserve the schema's length-check behavior when running on SQLite.
        connection.create_function("CHAR_LENGTH", 1, len)

    # A denied mutation must not produce a success audit record.
    audit = AsyncMock()
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(api.AuditService, "log", audit)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # Create the actual user-related tables so writes cannot hide behind session doubles.
        async with engine.begin() as connection:
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync,
                    tables=[Enterprise.__table__, Department.__table__, Role.__table__, api.User.__table__],
                )
            )
        # Seed an owner and employee in the same enterprise to isolate the role boundary.
        async with AsyncSession(engine, expire_on_commit=False) as db:
            # 调用 User 获取 owner，供后续业务分支继续处理。
            owner = api.User(
                id=9, username="test-owner", password_hash="unused", role="enterprise_owner", enterprise_id=7
            )
            # 调用 add_all 完成当前阶段的外部交互或状态处理。
            db.add_all(
                [
                    Enterprise(id=7, code="isolated-regression", name="Isolated regression"),
                    Department(id=3, enterprise_id=7, code="qa", name="QA", status="active"),
                    owner,
                    api.User(
                        id=10,
                        username="test-employee",
                        password_hash="unused",
                        role="employee",
                        enterprise_id=7,
                        department_id=3,
                    ),
                ]
            )
            # Commit the fixture before the request, then require rejection before audit or mutation.
            await db.commit()
            # 调用 update_user 获取 response，供后续业务分支继续处理。
            response = await api.update_user(10, UserUpdateRequest(role="admin"), current_user=owner, db=db)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert response.status_code == 403
            # 调用 assert_not_awaited 完成当前阶段的外部交互或状态处理。
            audit.assert_not_awaited()
        # A new session bypasses the identity map and verifies the persisted role independently.
        async with AsyncSession(engine) as db:
            # 调用 get 获取 persisted，供后续业务分支继续处理。
            persisted = await db.get(api.User, 10)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert persisted is not None and persisted.role == "employee"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # Release the database even if an authorization or persistence assertion fails.
        await engine.dispose()
