"""Verify first bootstrap on a clean release without any sample records."""

# 模块说明：实现 test_bootstrap_mysql 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 test_bootstrap_mysql 使用标准接口完成其职责
import asyncio

# 装配 SimpleNamespace 依赖，使 test_bootstrap_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_bootstrap_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import create_async_engine

# 装配 check_password_hash 依赖，使 test_bootstrap_mysql 使用标准接口完成其职责
from werkzeug.security import check_password_hash

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import bootstrap_service

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_release_schema


# 业务意图：Missing env fails cleanly; concurrent startups create one user and restarts preserve it.
async def test_clean_release_bootstraps_only_configured_admin_under_concurrent_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing env fails cleanly; concurrent startups create one user and restarts preserve it."""
    # 在受控上下文中执行操作，退出时自动释放或提交资源。
    with temporary_release_schema() as schema:
        # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
        engine = create_async_engine(
            URL.create(
                "mysql+aiomysql",
                username=settings.MYSQL_USER,
                password=settings.MYSQL_PASSWORD,
                host=settings.MYSQL_HOST,
                port=settings.MYSQL_PORT,
                database=schema,
                query={"charset": "utf8mb4"},
            )
        )
        # 调用 SimpleNamespace 获取 config，供后续业务分支继续处理。
        config = SimpleNamespace(INIT_ADMIN_USERNAME="", INIT_ADMIN_PASSWORD="FirstStartupPass123")
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(bootstrap_service, "engine", engine)
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        monkeypatch.setattr(bootstrap_service, "settings", config)
        # 调用 setenv 完成当前阶段的外部交互或状态处理。
        monkeypatch.setenv("INIT_USER_PASSWORD", "RemovedDemoPass123")
        # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
        try:
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            with pytest.raises(bootstrap_service.BootstrapError, match="INIT_ADMIN_USERNAME"):
                # 调用 initialize_users 完成当前阶段的外部交互或状态处理。
                await bootstrap_service.initialize_users()
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with engine.connect() as connection:
                # 保证内部不变量成立，避免无效状态继续传播。
                assert (await connection.execute(select(User.id))).all() == []

            # 准备 config.INIT_ADMIN_USERNAME，作为当前流程的中间状态或输出数据。
            config.INIT_ADMIN_USERNAME = "first_platform_owner"
            # 调用 gather 完成当前阶段的外部交互或状态处理。
            await asyncio.gather(*(bootstrap_service.initialize_users() for _ in range(3)))
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with engine.connect() as connection:
                # 调用 all 获取 users，供后续业务分支继续处理。
                users = (await connection.execute(select(User.__table__))).mappings().all()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert len(users) == 1
            # 准备 original，作为当前流程的中间状态或输出数据。
            original = users[0]
            # 保证内部不变量成立，避免无效状态继续传播。
            assert original["username"] == config.INIT_ADMIN_USERNAME and original["role"] == "admin"
            # 保证内部不变量成立，避免无效状态继续传播。
            assert original["is_active"] and original["enterprise_id"] is None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert original["email"] is None and original["employee_no"] is None
            # 保证内部不变量成立，避免无效状态继续传播。
            assert check_password_hash(original["password_hash"], config.INIT_ADMIN_PASSWORD)

            # 准备 config.INIT_ADMIN_USERNAME，作为当前流程的中间状态或输出数据。
            config.INIT_ADMIN_USERNAME = "changed_login"
            # 准备 config.INIT_ADMIN_PASSWORD，作为当前流程的中间状态或输出数据。
            config.INIT_ADMIN_PASSWORD = "ChangedPassword123"
            # 调用 initialize_users 完成当前阶段的外部交互或状态处理。
            await bootstrap_service.initialize_users()
            # 准备 config.INIT_ADMIN_USERNAME, config.INIT_ADMIN_PASSWORD，作为当前流程的中间状态或输出数据。
            config.INIT_ADMIN_USERNAME = config.INIT_ADMIN_PASSWORD = ""
            # 调用 initialize_users 完成当前阶段的外部交互或状态处理。
            await bootstrap_service.initialize_users()
            # 在受控上下文中执行操作，退出时自动释放或提交资源。
            async with engine.connect() as connection:
                # 调用 all 获取 after，供后续业务分支继续处理。
                after = (await connection.execute(select(User.__table__))).mappings().all()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert after == users
        # 处理前置分支未命中后的兜底路径，并完成必要收尾。
        finally:
            # 调用 dispose 完成当前阶段的外部交互或状态处理。
            await engine.dispose()
