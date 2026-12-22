"""临时完整 MySQL 库验证跨连接人数锁、当前读和短事务报表准入。"""

# 所有场景复用有路径/库名保护的随机完整库，不访问实际部署数据。
import asyncio

# 装配 Any 依赖，使 test_licensing_p2_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_licensing_p2_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_licensing_p2_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.transaction，避免在本模块复制其规则
from app.core.transaction import transactional_session

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.schemas.licensing，避免在本模块复制其规则
from app.domains.platform.schemas.licensing import LicensingImportInput

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import count_enabled_users, import_license, preview_license

# 复用真实实现 app.domains.platform.services.user_service，避免在本模块复制其规则
from app.domains.platform.services.user_service import UserService

# 复用真实实现 test.integration.test_licensing_mysql，避免在本模块复制其规则
from test.integration.test_licensing_mysql import (
    licensing_sessions as licensing_sessions,
)

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import install


async def seed_four(sessions: async_sessionmaker[AsyncSession]) -> None:
    """四个启用账号及两个停用账号，为争用最后名额提供完整真实数据。"""
    # 不通过业务创建准备前置状态，动作验证仍使用生产用户服务。
    async with sessions() as db:
        # 调用 db.add_all 完成 seed_four 此阶段的边界操作
        db.add_all(
            [
                User(id=i, username=f"license-p2-{i}", password_hash="isolated-test", role="admin", is_active=True)
                for i in range(1, 5)
            ]
            + [
                # 固定管理员抵扣之外保留四个计费名额，仍验证两个 worker 争用最后一名额。
                User(id=99, username="bootstrap-admin", password_hash="isolated-test", role="admin", is_active=True),
            ]
            + [
                User(
                    id=i,
                    username=f"license-disabled-{i}",
                    password_hash="isolated-test",
                    role="employee",
                    is_active=False,
                )
                for i in (100, 101)
            ]
        )
        # 提交事务，使本次数据库变更生效
        await db.commit()


@pytest.mark.parametrize("operation", ["create", "reactivate"])
async def test_mysql_only_one_worker_can_take_last_slot(
    licensing_sessions: async_sessionmaker[AsyncSession],
    issuer: Issuer,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    """两连接先取得相同旧快照，再争用最后名额；首次空部署初始化也必须串行。"""
    # 测试公钥仍进行真签名校验，默认上限取临时签名社区策略。
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 等待 seed_four 完成 test_mysql_only_one_worker_can_take_last_slot 此阶段的边界操作
    await seed_four(licensing_sessions)
    # 为 mysql_only_one_worker_can_take_last_slot 准备 barrier 场景数据
    barrier = asyncio.Barrier(2)

    async def submit(index: int) -> Any:
        """实际业务事务在两个独立连接中同时执行。"""
        # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
        async with licensing_sessions() as db:
            # 显式在 RR 隔离下建立旧人数快照，不能只验证顺序执行的 count。
            assert await count_enabled_users(db) == 4
            # 等待 barrier.wait 完成 submit 此阶段的边界操作
            await barrier.wait()
            # 根据 operation 识别可提前完成的路径，避免继续执行后续步骤
            if operation == "create":
                # 将 UserService.create_user、db、uuid4(…).hex、uuid4 交还调用方，作为 submit 的处理结果
                return await UserService.create_user(db, username="contender-" + uuid4().hex, password="test-password")
            # 将 UserService.update_user、db、index 交还调用方，作为 submit 的处理结果
            return await UserService.update_user(db, 100 + index, is_active=True)

    # 限时暴露锁序死锁，不让一个失败请求暗中回滚另一个成功账号。
    results = await asyncio.wait_for(asyncio.gather(submit(0), submit(1), return_exceptions=True), timeout=15)
    # 按此处筛选与映射规则准备 failures，限定后续处理的数据范围
    failures = [result for result in results if isinstance(result, Exception)]
    # 核对 len、failures 满足 mysql_only_one_worker_can_take_last_slot 的预期契约
    assert len(failures) == 1
    # 核对 isinstance、LicensingError、failures[索引].code、failures 满足 mysql_only_one_worker_can_take_last_slot 的预期契约
    assert isinstance(failures[0], LicensingError) and failures[0].code == "LICENSE_USER_LIMIT_EXCEEDED"
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 核对 count_enabled_users、db 满足 mysql_only_one_worker_can_take_last_slot 的预期契约
        assert await count_enabled_users(db) == 5
        # 核对 Await.scalars(…).one(…).version、Await.scalars(…).one、Await.scala… 满足 mysql_only_one_worker_can_take_last_s…
        assert (await db.execute(select(LicensingInstallation))).scalars().one().version == 1


async def test_mysql_import_current_read_rejects_stale_people_preview(
    licensing_sessions: async_sessionmaker[AsyncSession], issuer: Issuer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """导入事务早先看到四人，等待用户增长提交后必须看见第五人并拒绝旧预览。"""
    # 同一部署先建立四人商业许可，下一份预览仍绑定四人的事实。
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 等待 seed_four 完成 test_mysql_import_current_read_rejects_stale_people_preview 此阶段的边界操作
    await seed_four(licensing_sessions)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 等待 install 完成 test_mysql_import_current_read_rejects_stale_people_preview 此阶段的边界操作
        await install(db, issuer, components=[], limit=5)
        # 为 mysql_import_current_read_rejects_stale_people_preview 准备 identity 场景数据
        identity = await db.scalar(select(LicensingInstallation.deployment_id))
        # 为 mysql_import_current_read_rejects_stale_people_preview 准备 document 场景数据
        document = issuer.document({"deployment_id": identity, "revision": 2, "max_users": 4, "components": []})
        # 为 mysql_import_current_read_rejects_stale_people_preview 准备 preview 场景数据
        preview = await preview_license(db, document, verifier=issuer.verifier)

    # 用户写事务先持锁但尚未提交；导入连接保留旧人数快照并在锁上等待。
    async with licensing_sessions() as creator, licensing_sessions() as importer:
        # 核对 count_enabled_users、importer 满足 mysql_import_current_read_rejects_stale_people_preview 的预期契约
        assert await count_enabled_users(importer) == 4
        # 将数据库操作限定在 transactional_session(creator) 的生命周期内，由上下文完成退出处理
        async with transactional_session(creator):
            # 等待 UserService.create_user 完成 test_mysql_import_current_read_rejects_stale_people_preview 此阶段的边界操作
            await UserService.create_user(creator, username="fifth", password="test-password")
            # 为 mysql_import_current_read_rejects_stale_people_preview 准备 importing 场景数据
            importing = asyncio.create_task(
                import_license(
                    importer,
                    LicensingImportInput(
                        document=document,
                        expected_version=preview.installation_version,
                        preview_hash=preview.preview_hash,
                    ),
                    user_id=1,
                    verifier=issuer.verifier,
                )
            )
            # 只让已调度导入开始等锁，不依赖长时间 sleep 制造竞态。
            await asyncio.sleep(0)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_import_current_read_rejects_stale_people_preview 通过
        with pytest.raises(LicensingError, match="LICENSE_PREVIEW_STALE"):
            # 等待 asyncio.wait_for 完成 test_mysql_import_current_read_rejects_stale_people_preview 此阶段的边界操作
            await asyncio.wait_for(importing, timeout=10)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 核对 count_enabled_users、db 满足 mysql_import_current_read_rejects_stale_people_preview 的预期契约
        assert await count_enabled_users(db) == 5
        # 为 mysql_import_current_read_rejects_stale_people_preview 准备 row 场景数据
        row = await db.scalar(select(LicensingInstallation))
        # 核对 row、row.accepted_revision 满足 mysql_import_current_read_rejects_stale_people_preview 的预期契约
        assert row is not None and row.accepted_revision == 1


async def test_mysql_report_checks_committed_authorization_and_releases_safety_locks(
    licensing_sessions: async_sessionmaker[AsyncSession], issuer: Issuer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """陈旧事务不能绕过新许可；准入完成后用户撤销不等待原报表事务结束。"""
    # 安装真实自动分发组件，原连接先建立长期报表读取快照。
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 等待 seed_four 完成 test_mysql_report_checks_committed_authorization_and_releases_safety_locks 此阶段的边界操作
    await seed_four(licensing_sessions)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 等待 install 完成 test_mysql_report_checks_committed_authorization_and_releases_safety_locks 此阶段的边界操作
        await install(db, issuer, components=["reports.delivery_automation"], limit=5)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as report:
        # 核对 count_enabled_users、report 满足 mysql_report_checks_committed_authorization_and_releases_safety_locks 的预期契约
        assert await count_enabled_users(report) == 4
        # 等待 gate.require_report_delivery 完成 test_mysql_report_checks_committed_authorization_and_releases_safety_locks…
        await gate.require_report_delivery(report)

        async def revoke() -> None:
            """原报表会话仍活跃时，独立安全操作必须立即取得用户行。"""
            # 停用不走商业准入，短事务守卫不应残留用户行锁。
            async with licensing_sessions() as db:
                # 等待 UserService.update_user 完成 revoke 此阶段的边界操作
                await UserService.update_user(db, 4, is_active=False)

        # 等待 asyncio.wait_for 完成 test_mysql_report_checks_committed_authorization_and_releases_safety_locks 此阶段的边界操作
        await asyncio.wait_for(revoke(), timeout=3)
        # 第二连接缩减权益，原 report 的旧快照不能继续开启新商业动作。
        async with licensing_sessions() as db:
            # 等待 install 完成 test_mysql_report_checks_committed_authorization_and_releases_safety_locks 此阶段的边界操作
            await install(db, issuer, components=[], limit=5, revision=2)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_report_checks_committed_authorization_and_releases_safety_locks 通过
        with pytest.raises(LicensingError, match="LICENSE_COMPONENT_NOT_AUTHORIZED"):
            # 等待 gate.require_report_delivery 完成 test_mysql_report_checks_committed_authorization_and_releases_safety_l…
            await gate.require_report_delivery(report)


async def test_mysql_model_inference_uses_fresh_snapshot_after_limit_shrink(
    licensing_sessions: async_sessionmaker[AsyncSession], issuer: Issuer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """新模型准入使用新读视图，不被网关幂等查找留下的旧快照掩盖。"""
    # 复用验签器，但保留请求会话里已建立的 REPEATABLE READ 快照以模拟幂等查找。
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 等待 seed_four 完成 test_mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 此阶段的边界操作
    await seed_four(licensing_sessions)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as installer:
        # 等待 install 完成 test_mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 此阶段的边界操作
        await install(installer, issuer, components=[], limit=6)
        # 等待 UserService.create_user 完成 test_mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 此阶段的边界操作
        await UserService.create_user(installer, username="model-fifth", password="test-password")
        # 等待 UserService.create_user 完成 test_mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 此阶段的边界操作
        await UserService.create_user(installer, username="model-sixth", password="test-password")
    # 将数据库操作限定在 licensing_sessions(), licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as request, licensing_sessions() as renewer:
        # 核对 count_enabled_users、request 满足 mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 的预期契约
        assert await count_enabled_users(request) == 6
        # 请求当前事务仍可见旧上限；并发修订只影响之后的新模型请求。
        await install(renewer, issuer, components=[], limit=5, revision=2)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 通过
        with pytest.raises(LicensingError, match="LICENSE_USER_LIMIT_EXCEEDED"):
            # 等待 gate.require_model_inference 完成 test_mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 此阶段的…
            await gate.require_model_inference(request)
        # 为 mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 准备 capabilities 场景数据
        capabilities = await gate.get_licensing_capabilities(request)
        # 核对 capabilities.actions[索引].allowed、capabilities.actions 满足 mysql_model_inference_uses_fresh_snapshot_after_l…
        assert not capabilities.actions["model.inference"].allowed
        # 核对 capabilities.actions[索引].reason_code、capabilities.actions 满足 mysql_model_inference_uses_fresh_snapshot_aft…
        assert capabilities.actions["model.inference"].reason_code == "LICENSE_USER_LIMIT_EXCEEDED"
    # 修订只变更授权状态；既有成员数据仍在数据库中，供管理员整改或恢复使用。
    async with licensing_sessions() as db:
        # 核对 count_enabled_users、db 满足 mysql_model_inference_uses_fresh_snapshot_after_limit_shrink 的预期契约
        assert await count_enabled_users(db) == 6


@pytest.mark.parametrize("pool_size", [1, 3])
async def test_mysql_saturated_main_pool_can_complete_admission(
    licensing_sessions: async_sessionmaker[AsyncSession],
    issuer: Issuer,
    monkeypatch: pytest.MonkeyPatch,
    pool_size: int,
) -> None:
    """Single-slot and fully occupied main pools retain transactions while admission completes."""
    # 为 mysql_saturated_main_pool_can_complete_admission 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 等待 seed_four 完成 test_mysql_saturated_main_pool_can_complete_admission 此阶段的边界操作
    await seed_four(licensing_sessions)
    # 将数据库操作限定在 licensing_sessions() 的生命周期内，由上下文完成退出处理
    async with licensing_sessions() as db:
        # 等待 install 完成 test_mysql_saturated_main_pool_can_complete_admission 此阶段的边界操作
        await install(db, issuer, components=["reports.delivery_automation"])
    # 为 mysql_saturated_main_pool_can_complete_admission 准备 engine 场景数据
    engine = create_async_engine(
        licensing_sessions.kw["bind"].url,
        pool_size=pool_size,
        max_overflow=0,
        pool_timeout=0.2,
        connect_args={"init_command": "SET time_zone = '+00:00'"},
    )
    # 为 mysql_saturated_main_pool_can_complete_admission 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False, info=licensing_sessions.kw["info"])
    # 为 mysql_saturated_main_pool_can_complete_admission 准备 barrier 场景数据
    barrier = asyncio.Barrier(pool_size)

    # 定义异步函数 worker，封装此处处理步骤
    async def worker() -> None:
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 count_enabled_users、db 满足 worker 的预期契约
            assert await count_enabled_users(db) == 4
            # 为 worker 准备 transaction 场景数据
            transaction = db.get_transaction()
            # 等待 barrier.wait 完成 worker 此阶段的边界操作
            await barrier.wait()
            # 等待 gate.require_model_inference 完成 worker 此阶段的边界操作
            await gate.require_model_inference(db)
            # 等待 gate.require_report_delivery 完成 worker 此阶段的边界操作
            await gate.require_report_delivery(db)
            # 核对 Await.actions[索引].allowed、Await.actions、gate.get_licensing_capab… 满足 worker 的预期契约
            assert (await gate.get_licensing_capabilities(db)).actions["user.create_enabled"].allowed
            # 核对 transaction、db.get_transaction 满足 worker 的预期契约
            assert db.get_transaction() is transaction
            # 等待 barrier.wait 完成 worker 此阶段的边界操作
            await barrier.wait()

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 asyncio.timeout(10), asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(10), asyncio.TaskGroup() as tasks:
            # 逐轮处理 range、pool_size，使 test_mysql_saturated_main_pool_can_complete_admission 按声明的范围推进
            for _ in range(pool_size):
                # 调用 tasks.create_task 完成 test_mysql_saturated_main_pool_can_complete_admission 此阶段的边界操作
                tasks.create_task(worker())
        # 核对 engine.pool.checkedout 满足 mysql_saturated_main_pool_can_complete_admission 的预期契约
        assert engine.pool.checkedout() == 0
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_mysql_saturated_main_pool_can_complete_admission 结束后继续占用该资源
        await engine.dispose()
