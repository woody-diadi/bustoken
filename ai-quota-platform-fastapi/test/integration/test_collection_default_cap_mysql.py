"""Current MySQL locking proves default cap mode only before any policy is configured."""

# 装配 asyncio 依赖，使 test_collection_default_cap_mysql 使用标准接口完成其职责
import asyncio

# 装配 SimpleNamespace 依赖，使 test_collection_default_cap_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_collection_default_cap_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 复用真实实现 app.domains.accounting.gateway_production，避免在本模块复制其规则
from app.domains.accounting.gateway_production import SqlAlchemyGatewayLifecycle

# 复用真实实现 app.domains.accounting.gateway_runtime，避免在本模块复制其规则
from app.domains.accounting.gateway_runtime import GatewayStateError

# 复用真实实现 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import ProviderUsageCapPolicy

# 复用真实实现 app.domains.supply.provider_cap_repository，避免在本模块复制其规则
from app.domains.supply.provider_cap_repository import SqlAlchemyProviderCapRepository

# 复用真实实现 test.support.collection_mysql，避免在本模块复制其规则
from test.support.collection_mysql import async_database, collection_database, collection_fixture


# 验证 absent_cap_range_is_locked_and_committed_draft_disables_default 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_absent_cap_range_is_locked_and_committed_draft_disables_default():
    # 把资源使用限定在 collection_database() 内，退出时交还上下文管理器收尾
    with collection_database() as database:
        # 调用 collection_fixture 完成 test_absent_cap_range_is_locked_and_committed_draft_disables_default 此阶段的边界操作
        collection_fixture(database)
        # 为 absent_cap_range_is_locked_and_committed_draft_disables_default 准备 (engine, sessions) 场景数据
        engine, sessions = async_database(database)
        # 为 absent_cap_range_is_locked_and_committed_draft_disables_default 准备 lifecycle 场景数据
        lifecycle = SqlAlchemyGatewayLifecycle(sessions, redis=SimpleNamespace())

        # 定义异步函数 resolve，接收 db
        async def resolve(db):
            # 将 lifecycle._provider_cap_policy、db、SqlAlchemyProviderC… 交还调用方，作为 resolve 的处理结果
            return await lifecycle._provider_cap_policy(
                db,
                SqlAlchemyProviderCapRepository(db),
                enterprise_id=7101,
                access_key_id=1,
                department_id=1,
                cycle_key="current",
            )

        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as reader:
                # 核对 resolve、reader 满足 absent_cap_range_is_locked_and_committed_draft_disables_default 的预期契约
                assert await resolve(reader) is None
                # 为 absent_cap_range_is_locked_and_committed_draft_disables_default 准备 started 场景数据
                started = asyncio.Event()

                # 定义异步函数 configure，封装此处处理步骤
                async def configure():
                    # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                    async with sessions.begin() as writer:
                        # 通过 writer.add 维护 configure 的阶段集合，使后续成员处理基于最新状态
                        writer.add(
                            ProviderUsageCapPolicy(
                                enterprise_id=7101,
                                scope_type="enterprise",
                                scope_id=7101,
                                version_no=1,
                                status="draft",
                                effective_from_cycle_key="future",
                                unlisted_provider_mode="deny",
                                created_by_user_id=7101,
                            )
                        )
                        # 调用 started.set 完成 configure 此阶段的边界操作
                        started.set()
                        # 调用 writer.flush 执行其约定操作
                        await writer.flush()

                # 为 absent_cap_range_is_locked_and_committed_draft_disables_default 准备 pending 场景数据
                pending = asyncio.create_task(configure())
                # 等待 started.wait 完成 test_absent_cap_range_is_locked_and_committed_draft_disables_default 此阶段的边界操作
                await started.wait()
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 absent_cap_range_is_locked_and_committed_draft_disables_default 通过
                    with pytest.raises(TimeoutError):
                        # 等待 asyncio.wait_for 完成 test_absent_cap_range_is_locked_and_committed_draft_disables_default 此…
                        await asyncio.wait_for(asyncio.shield(pending), 0.1)
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 调用 reader.rollback 执行其约定操作
                    await reader.rollback()
                    # 求值 await pending
                    await pending
                # Establish the ordinary RR view first; eligibility still uses a locking current read.
                await reader.execute(select(ProviderUsageCapPolicy))
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 absent_cap_range_is_locked_and_committed_draft_disables_default 通过
                with pytest.raises(GatewayStateError, match="provider_cap_policy_unavailable"):
                    # 等待 resolve 完成 test_absent_cap_range_is_locked_and_committed_draft_disables_default 此阶段的边界操作
                    await resolve(reader)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 test_absent_cap_range_is_locked_and_committed_draft_disables_default 结束后继续占用该资源
            await engine.dispose()
