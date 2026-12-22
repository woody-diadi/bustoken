"""Real MySQL: export claims must not hold the enterprise hostage during file I/O."""

# 装配 asyncio 依赖，使 test_export_claim_isolation_mysql 使用标准接口完成其职责
import asyncio

# 装配 UTC, datetime, timedelta 依赖，使 test_export_claim_isolation_mysql 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 sha256 依赖，使 test_export_claim_isolation_mysql 使用标准接口完成其职责
from hashlib import sha256

# 装配 uuid4 依赖，使 test_export_claim_isolation_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_export_claim_isolation_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select, update

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker

# 复用真实实现 app.domains.background_runtime，避免在本模块复制其规则
from app.domains.background_runtime import _claim_export_schedules

# 复用真实实现 app.domains.configuration.models，避免在本模块复制其规则
from app.domains.configuration.models import ExportSchedule

# 复用真实实现 app.domains.governance.overdraft，避免在本模块复制其规则
from app.domains.governance.overdraft import load_policy

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 test.integration.test_provider_account_creation_mysql，避免在本模块复制其规则
from test.integration.test_provider_account_creation_mysql import _account_engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_acceptance_schema


# 为 export_claim_isolation_mysql 准备 pytestmark 场景数据
pytestmark = pytest.mark.integration


# 定义函数 export_claim_schema，封装此处处理步骤
@pytest.fixture(scope="module")
def export_claim_schema():
    # 把资源使用限定在 temporary_acceptance_schema() 内，退出时交还上下文管理器收尾
    with temporary_acceptance_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


# 验证 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 场景，使用独立测试输入和断言
@pytest.mark.asyncio
async def test_export_claim_keeps_schedule_mutex_but_not_enterprise_mutex(export_claim_schema):
    # 为 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 准备 engine 场景数据
    engine = _account_engine(export_claim_schema)
    # 为 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 now 捕获时间基准，后续时间比较复用这一时点
    now = datetime.now(UTC)
    # 为 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 准备 code 场景数据
    code = "claim-isolation-" + uuid4().hex[:12]
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as db:
            # 等待 db.execute 完成 test_export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 此阶段的边界操作
            await db.execute(update(Enterprise).where(Enterprise.id == 1).values(is_active=True))
            # 为 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 准备 schedule 场景数据
            schedule = ExportSchedule(
                enterprise_id=1,
                schedule_code=code,
                name=code,
                scope_type="enterprise",
                scope_key="enterprise:1",
                filter_spec={},
                filter_hash=sha256(code.encode()).digest(),
                frequency="daily",
                schedule_spec={},
                timezone="UTC",
                format="csv",
                next_run_at=now - timedelta(seconds=1),
                status="active",
            )
            # 通过 db.add 维护 test_export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 的阶段集合，使后续成员处理基于最新状态
            db.add(schedule)
        # Separate live connections. A real admission S lock previously caused the JOIN claim to skip the row.
        async with sessions.begin() as admission, sessions.begin() as exporter:
            # 等待 admission.execute 完成 test_export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 此阶段的边界操作
            await admission.execute(select(Enterprise.id).where(Enterprise.id == 1).with_for_update(read=True))
            # 为 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 准备 claimed 场景数据
            claimed = await asyncio.wait_for(_claim_export_schedules(exporter, now), timeout=2)
            # 核对 row.id、schedule.id、claimed 满足 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 的预期契约
            assert [row.id for row in claimed] == [schedule.id]
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as second_exporter:
                # 核对 asyncio.wait_for、_claim_export_schedules、second_exporter、now 满足 export_claim_keeps_schedule_mutex_…
                assert await asyncio.wait_for(_claim_export_schedules(second_exporter, now), timeout=2) == []
        # Reverse direction: while export owns the schedule row, actual policy admission can still take S.
        async with sessions.begin() as exporter:
            # 核对 len、_claim_export_schedules、exporter、now 满足 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex…
            assert len(await _claim_export_schedules(exporter, now)) == 1
            # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
            async with sessions.begin() as admission:
                # 为 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 准备 policy 场景数据
                policy = await asyncio.wait_for(load_policy(admission, 1), timeout=2)
                # 核对 policy.enabled 满足 export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 的预期契约
                assert not policy.enabled
            # Deactivation does not wait for file generation; accepted work may finish, new claims are barred.
            async with sessions.begin() as administration:
                # 等待 asyncio.wait_for 完成 test_export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 此阶段的边界操作
                await asyncio.wait_for(
                    administration.execute(update(Enterprise).where(Enterprise.id == 1).values(is_active=False)),
                    timeout=2,
                )
        # 将数据库操作限定在 sessions.begin() 的生命周期内，由上下文完成退出处理
        async with sessions.begin() as later_exporter:
            # 核对 _claim_export_schedules、later_exporter、now 满足 export_claim_keeps_schedule_mutex_but_not_enterprise_mut…
            assert await _claim_export_schedules(later_exporter, now) == []
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_export_claim_keeps_schedule_mutex_but_not_enterprise_mutex 结束后继续占用该资源
        await engine.dispose()
