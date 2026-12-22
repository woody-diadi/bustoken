"""在受保护的随机临时 MySQL 库中验证授权并发和增量升级。"""

# 复用项目临时库保护，不连接或改写配置中的业务数据库。
import asyncio

# 装配 AsyncIterator 依赖，使 test_licensing_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 Path 依赖，使 test_licensing_mysql 使用标准接口完成其职责
# 装配 re 依赖，使 test_licensing_mysql 使用标准接口完成其职责
# 装配 uuid4 依赖，使 test_licensing_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_licensing_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 真实签名和数据库事务沿用生产实现；测试密钥不使用本机正式私钥。
from app.core.config import settings

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingImportInput

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import (
    get_licensing_status,
    import_license,
    initialize_installation,
    preview_license,
)

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_release_schema

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer

# 复用真实实现 tools.validate_mysql_release，避免在本模块复制其规则
from tools.validate_mysql_release import _require_safe_schema


@pytest.fixture
async def licensing_sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """为一个用例创建并最终销毁独立的完整临时库。"""
    # 随机库此前必须不存在，异常退出也仅清理自有库。
    with temporary_release_schema() as schema:
        # 调用 _require_safe_schema 完成 licensing_sessions 此阶段的边界操作
        _require_safe_schema(schema)
        # 为 licensing_sessions 准备 url 场景数据
        url = URL.create(
            "mysql+aiomysql",
            username=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            database=schema,
            query={"charset": "utf8mb4"},
        )
        # 为 licensing_sessions 准备 engine 场景数据
        engine = create_async_engine(url, connect_args={"init_command": "SET time_zone = '+00:00'"})
        # 为 licensing_sessions 准备 admission_engine 场景数据
        admission_engine = create_async_engine(
            url, pool_size=1, max_overflow=0, connect_args={"init_command": "SET time_zone = '+00:00'"}
        )
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 async_sessionmaker(engine, expire_on_commit=False, info={'licensing_session_facto…
            yield async_sessionmaker(
                engine,
                expire_on_commit=False,
                info={"licensing_session_factory": async_sessionmaker(admission_engine, expire_on_commit=False)},
            )
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Both pools belong to this disposable schema, never the configured business database.
            try:
                # 完成 admission_engine.dispose 的资源收尾，避免 licensing_sessions 结束后继续占用该资源
                await admission_engine.dispose()
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 完成 engine.dispose 的资源收尾，避免 licensing_sessions 结束后继续占用该资源
                await engine.dispose()


async def test_mysql_concurrent_import_accepts_one_complete_snapshot(
    licensing_sessions: async_sessionmaker[AsyncSession], issuer: Issuer
) -> None:
    """两个独立会话同时提交同一预览版本，只有一个能更新授权及审计。"""
    # 临时管理员仅写入随机测试库，满足真实审计上下文。
    async with licensing_sessions() as db:
        # 为 mysql_concurrent_import_accepts_one_complete_snapshot 准备 actor 场景数据
        actor = User(
            username="license-test-" + uuid4().hex,
            password_hash="isolated-test-hash",
            role="admin",
            is_active=True,
        )
        # 通过 db.add 维护 test_mysql_concurrent_import_accepts_one_complete_snapshot 的阶段集合，使后续成员处理基于最新状态
        db.add(actor)
        # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
        await db.flush()
        # 为 mysql_concurrent_import_accepts_one_complete_snapshot 准备 actor_id 场景数据
        actor_id = actor.id
        # 提交事务，使本次数据库变更生效
        await db.commit()
        # 为 mysql_concurrent_import_accepts_one_complete_snapshot 准备 installation 场景数据
        installation = await initialize_installation(db, user_id=actor_id)
        # 为 mysql_concurrent_import_accepts_one_complete_snapshot 准备 first 场景数据
        first = issuer.document({"deployment_id": installation.deployment_id})
        # 为 mysql_concurrent_import_accepts_one_complete_snapshot 准备 second 场景数据
        second = issuer.document(
            {"deployment_id": installation.deployment_id, "revision": 2, "components": ["branding.customization"]}
        )
        # 按此处筛选与映射规则准备 previews，限定后续处理的数据范围
        previews = [await preview_license(db, document, verifier=issuer.verifier) for document in (first, second)]

    async def submit(index: int) -> object:
        """每个竞争者使用独立连接和事务，复现 MySQL 行锁等待。"""
        # 共享旧版本，但各自提交完整文件与对应预览摘要。
        async with licensing_sessions() as db:
            # 为 submit 准备 preview 场景数据
            preview = previews[index]
            # 为 submit 准备 body 场景数据
            body = LicensingImportInput(
                document=(first, second)[index],
                expected_version=preview.installation_version,
                preview_hash=preview.preview_hash,
            )
            # 将 import_license、db、body、actor_id、issuer.verifier 交还调用方，作为 submit 的处理结果
            return await import_license(db, body, user_id=actor_id, verifier=issuer.verifier)

    # 同时提交，不能用串行测试代替真实行锁与 CAS 竞争。
    results = await asyncio.gather(submit(0), submit(1), return_exceptions=True)
    # 按此处筛选与映射规则准备 failures，限定后续处理的数据范围
    failures = [result for result in results if isinstance(result, Exception)]
    # 核对 len、failures 满足 mysql_concurrent_import_accepts_one_complete_snapshot 的预期契约
    assert len(failures) == 1
    # 核对 isinstance、LicensingError、failures[索引].code、failures 满足 mysql_concurrent_import_accepts_one_complete_snapshot …
    assert isinstance(failures[0], LicensingError) and failures[0].code == "LICENSE_STATE_CONFLICT"
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 为 mysql_concurrent_import_accepts_one_complete_snapshot 准备 status 场景数据
        status = await get_licensing_status(db, verifier=issuer.verifier)
        # 核对 status.installation_version、status.license_revision 满足 mysql_concurrent_import_accepts_one_complete_snapsh…
        assert status.installation_version == 2 and status.license_revision in {1, 2}
        # 核对 status.license_verification 满足 mysql_concurrent_import_accepts_one_complete_snapshot 的预期契约
        assert status.license_verification == "verified"
        # 核对 db.scalar、select(…).select_from、AuditOutboxEvent、select、func.cou… 满足 mysql_concurrent_import_accepts_one_c…
        assert await db.scalar(select(func.count()).select_from(AuditOutboxEvent)) == 2
        # 核对 db.scalar、select(…).select_from、LicensingInstallation、select、fun… 满足 mysql_concurrent_import_accepts_one_c…
        assert await db.scalar(select(func.count()).select_from(LicensingInstallation)) == 1
