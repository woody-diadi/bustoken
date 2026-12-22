"""Verify scalar chain checks against an owned MySQL release schema."""

# 装配 AsyncIterator 依赖，使 test_remaining_hotpaths_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 os 依赖，使 test_remaining_hotpaths_mysql 使用标准接口完成其职责
import os

# 装配 pytest 依赖，使 test_remaining_hotpaths_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql


# Opt-in starts a loopback child; it never uses a configured deployment endpoint or business schema.
pytestmark = pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned MySQL")


@pytest.fixture(scope="module")
def private_mysql():
    """Temporarily route test helpers only to a server whose datadir ownership was verified."""
    # 把资源使用限定在 owned_mysql('BUSTOKEN_REMAINING_HOTPATH_PASSWORD'), pytest.MonkeyPatch.context() 内，退出时交还上下文管理器收尾
    with owned_mysql("BUSTOKEN_REMAINING_HOTPATH_PASSWORD") as endpoint, pytest.MonkeyPatch.context() as patch:
        # 逐轮处理 Dict.items、endpoint.host、endpoint.port、endpoint.user，使 private_mysql 按声明的范围推进
        for name, value in {
            "MYSQL_HOST": endpoint.host,
            "MYSQL_PORT": endpoint.port,
            "MYSQL_USER": endpoint.user,
            "MYSQL_PASSWORD": "",
        }.items():
            # 为 private_mysql 替换此处依赖，使测试输入和外部副作用可控
            patch.setattr(settings, name, value)
        # 向调用方逐项交付 空值
        yield


@pytest.fixture
async def source_engine(private_mysql) -> AsyncIterator[AsyncEngine]:
    """Apply all production CHECK/FK constraints, then remove the uniquely owned schema."""
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 为 source_engine 准备 engine 场景数据
        engine = _engine(schema)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 engine
            yield engine
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Close connections before dropping only this fixture's database.
            await engine.dispose()


async def test_scalar_chain_historical_tampering_mysql(source_engine, monkeypatch, tmp_path):
    """Real MySQL JSON/date processors preserve hashes and detect anchored historical changes."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.ext.asyncio import async_sessionmaker

    # 复用真实实现 app.domains.integrations，避免在本模块复制其规则
    from app.domains.integrations import content_integrity_verification as verification

    # 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
    from app.domains.platform.models.enterprise import Enterprise

    # 复用真实实现 test.unit.test_remaining_hotpath_categories，避免在本模块复制其规则
    from test.unit.test_remaining_hotpath_categories import (
        test_full_history_scalar_verification_preserves_old_tamper_detection,
    )

    # 为 scalar_chain_historical_tampering_mysql 准备 sessions 场景数据
    sessions = async_sessionmaker(source_engine, expire_on_commit=False)
    # Use ORM defaults, just like the shared quota fixture, when seeding the real release schema.
    async with sessions.begin() as session:
        # 通过 session.add 维护 test_scalar_chain_historical_tampering_mysql 的阶段集合，使后续成员处理基于最新状态
        session.add(Enterprise(id=7, name="Synthetic", code="scalar-integrity"))
    # 为 scalar_chain_historical_tampering_mysql 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(verification, "async_session", sessions)
    # 等待 test_full_history_scalar_verification_preserves_old_tamper_detection 完成 test_scalar_chain_historical_tampering…
    await test_full_history_scalar_verification_preserves_old_tamper_detection(sessions, monkeypatch, tmp_path)
