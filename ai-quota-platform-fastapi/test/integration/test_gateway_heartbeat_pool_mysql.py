"""Real driver transaction cleanup when response completion overlaps a heartbeat."""

# Use an owned schema and real aiomysql connections; never exercise deployment MySQL.
import asyncio

# 装配 pytest 依赖，使 test_gateway_heartbeat_pool_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.accounting.gateway_heartbeat，避免在本模块复制其规则
from app.domains.accounting.gateway_heartbeat import PeriodicHeartbeat

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.integration.test_statement_settlement_mysql，避免在本模块复制其规则
from test.integration.test_statement_settlement_mysql import settlement_schema as settlement_schema


# 为 gateway_heartbeat_pool_mysql 准备 pytestmark 场景数据
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_completed_response_returns_every_heartbeat_connection(settlement_schema):
    """Stopping while real SQL is running joins cleanup and returns all checked-out slots."""
    # Repeated overlap exposes cumulative pool loss instead of checking only one lucky cancellation.
    engine = _engine(settlement_schema)
    # 为 completed_response_returns_every_heartbeat_connection 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 completed_response_returns_every_heartbeat_connection 准备 completed 场景数据
    completed = 0
    # 为 completed_response_returns_every_heartbeat_connection 准备 cancelled 场景数据
    cancelled = 0

    # 定义异步函数 overlap，封装此处处理步骤
    async def overlap():
        # 为 overlap 准备 entered 场景数据
        entered = asyncio.Event()

        # 定义异步函数 renew，封装此处处理步骤
        async def renew():
            # 复用并允许修改外层函数的状态 completed, cancelled
            nonlocal completed, cancelled
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
                async with sessions.begin() as db:
                    # 等待 db.execute 完成 renew 此阶段的边界操作
                    await db.execute(text("SELECT 1"))
                    # 调用 entered.set 完成 renew 此阶段的边界操作
                    entered.set()
                    # This query is genuinely pending when the owner requests shutdown.
                    await db.execute(text("SELECT SLEEP(0.05)"))
                # 推进 completed 的累计状态，让后续判定包含本轮处理结果
                completed += 1
            # 捕获此处列出的异常，按该分支的规则处理失败
            except asyncio.CancelledError:
                # 推进 cancelled 的累计状态，让后续判定包含本轮处理结果
                cancelled += 1
                # 终止 renew 此条失败路径，将异常交给调用方决定后续处理
                raise

        # 为 overlap 准备 heartbeat 场景数据
        heartbeat = PeriodicHeartbeat(renew, interval=0.15)
        # 调用 heartbeat.start 完成 overlap 此阶段的边界操作
        heartbeat.start()
        # 等待 entered.wait 完成 overlap 此阶段的边界操作
        await entered.wait()
        # 完成 heartbeat.stop 的资源收尾，避免 overlap 结束后继续占用该资源
        await heartbeat.stop()

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 range，使 test_completed_response_returns_every_heartbeat_connection 按声明的范围推进
        for _ in range(3):
            # 等待 asyncio.wait_for 完成 test_completed_response_returns_every_heartbeat_connection 此阶段的边界操作
            await asyncio.wait_for(asyncio.gather(*(overlap() for _ in range(8))), 10)
        # Emit only counters so baseline and fixed runs can distinguish cancellation from proven slot loss.
        checked_out = engine.pool.checkedout()
        # 通过 print 交付 test_completed_response_returns_every_heartbeat_connection 的输出，使调用方或后续步骤取得结果
        print(f"heartbeat_pool completed={completed} cancelled={cancelled} checked_out={checked_out}")
        # 核对 checked_out 满足 completed_response_returns_every_heartbeat_connection 的预期契约
        assert checked_out == 0
        # 核对 completed、cancelled 满足 completed_response_returns_every_heartbeat_connection 的预期契约
        assert completed == 24 and cancelled == 0
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 db.scalar、text 满足 completed_response_returns_every_heartbeat_connection 的预期契约
            assert await db.scalar(text("SELECT 1")) == 1
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # This disposes only the test's own connections before its private schema is removed.
        await engine.dispose()
