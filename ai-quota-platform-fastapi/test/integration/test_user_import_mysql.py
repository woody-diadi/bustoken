"""真实 MySQL 验证导入回滚、大小写唯一性和两个批次争用最后名额。"""

# 所有数据只进入具有所有权保护的随机库，复用生产角色与签名准入。
import asyncio

# 装配 pytest 依赖，使 test_user_import_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.governance.models，避免在本模块复制其规则
from app.domains.governance.models import Department

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_service

# 复用真实实现 test.integration.test_licensing_mysql，避免在本模块复制其规则
from test.integration.test_licensing_mysql import licensing_sessions as licensing_sessions

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer

# 复用真实实现 test.unit.test_user_import，避免在本模块复制其规则
from test.unit.test_user_import import upload, user_row, workbook_bytes


async def test_mysql_import_atomicity_and_concurrent_last_slot(
    licensing_sessions: async_sessionmaker[AsyncSession], issuer: Issuer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """失败批次无副作用，最后一个名额在不同连接上只能被一个批次占用。"""
    # 为 mysql_import_atomicity_and_concurrent_last_slot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 为 mysql_import_atomicity_and_concurrent_last_slot 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(licensing_service, "get_license_verifier", lambda: issuer.verifier)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 通过 db.add 维护 test_mysql_import_atomicity_and_concurrent_last_slot 的阶段集合，使后续成员处理基于最新状态
        db.add(Enterprise(id=2, code="import-test", name="Import test"))
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 通过 db.add 维护 test_mysql_import_atomicity_and_concurrent_last_slot 的阶段集合，使后续成员处理基于最新状态
        db.add(Department(id=20, enterprise_id=2, code="eng", name="Engineering", status="active"))
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 调用 db.add_all 完成 test_mysql_import_atomicity_and_concurrent_last_slot 此阶段的边界操作
        db.add_all(
            [
                User(id=1, username="admin", password_hash="unused", role="admin", enterprise_id=1),
                User(id=2, username="owner", password_hash="unused", role="enterprise_owner", enterprise_id=2),
                User(
                    id=3,
                    username="Registered",
                    password_hash="unused",
                    role="employee",
                    enterprise_id=2,
                    department_id=20,
                ),
            ]
        )
        # 提交事务，使本次数据库变更生效
        await db.commit()
        # MySQL 排序规则下大小写重复同样拒绝，并撤销此前已经 flush 的有效行。
        duplicate = await upload(db, workbook_bytes([user_row("first"), user_row("REGISTERED")]))
        # 核对 duplicate.status_code 满足 mysql_import_atomicity_and_concurrent_last_slot 的预期契约
        assert duplicate.status_code == 400, duplicate.text
        # 核对 db.scalar、select(…).select_from、User、select、func.count 满足 mysql_import_atomicity_and_concurrent_last_slot …
        assert await db.scalar(select(func.count()).select_from(User)) == 3
        # 核对 db.scalar、select(…).select_from、AuditOutboxEvent、select、func.cou… 满足 mysql_import_atomicity_and_concurrent…
        assert await db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 0
        # 为 mysql_import_atomicity_and_concurrent_last_slot 准备 over_limit 场景数据
        over_limit = await upload(db, workbook_bytes([user_row(f"batch-{i}") for i in range(4)]))
        # 核对 over_limit.status_code 满足 mysql_import_atomicity_and_concurrent_last_slot 的预期契约
        assert over_limit.status_code == 400, over_limit.text
        # 核对 licensing_service.count_enabled_users、db 满足 mysql_import_atomicity_and_concurrent_last_slot 的预期契约
        assert await licensing_service.count_enabled_users(db) == 2
        # 为 mysql_import_atomicity_and_concurrent_last_slot 准备 successful 场景数据
        successful = await upload(db, workbook_bytes([user_row("first"), user_row("second")]))
        # 核对 successful.status_code 满足 mysql_import_atomicity_and_concurrent_last_slot 的预期契约
        assert successful.status_code == 200, successful.text
        # 核对 licensing_service.count_enabled_users、db 满足 mysql_import_atomicity_and_concurrent_last_slot 的预期契约
        assert await licensing_service.count_enabled_users(db) == 4
    # 为 mysql_import_atomicity_and_concurrent_last_slot 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)

    async def submit(index: int) -> int:
        """先建立相同旧读视图，再通过真实部署锁序列化最后名额。"""
        # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
        async with licensing_sessions() as db:
            # 核对 licensing_service.count_enabled_users、db 满足 submit 的预期契约
            assert await licensing_service.count_enabled_users(db) == 4
            # 等待 barrier.wait 完成 submit 此阶段的边界操作
            await barrier.wait()
            # 保留 response 的实际执行结果，供 submit 核对行为
            response = await upload(db, workbook_bytes([user_row(f"concurrent-{index}")]))
            # 将 int、response.status_code 交还调用方，作为 submit 的处理结果
            return int(response.status_code)

    # 核对 sorted、asyncio.gather、submit 满足 mysql_import_atomicity_and_concurrent_last_slot 的预期契约
    assert sorted(await asyncio.gather(submit(1), submit(2))) == [200, 400]
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 核对 licensing_service.count_enabled_users、db 满足 mysql_import_atomicity_and_concurrent_last_slot 的预期契约
        assert await licensing_service.count_enabled_users(db) == 5
        # 核对 db.scalar、select(…).select_from、User、select、func.count 满足 mysql_import_atomicity_and_concurrent_last_slot …
        assert await db.scalar(select(func.count()).select_from(User)) == 6
        # 核对 db.scalar、select(…).select_from、AuditOutboxEvent、select、func.cou… 满足 mysql_import_atomicity_and_concurrent…
        assert await db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 5
