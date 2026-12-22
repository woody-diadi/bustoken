"""Saturated real pools must not make admission wait for its own business connections."""

# 装配 asyncio 依赖，使 test_licensing_connections 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 test_licensing_connections 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 Path 依赖，使 test_licensing_connections 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_licensing_connections 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 pytest 依赖，使 test_licensing_connections 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Column, Integer, MetaData, Table, event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.core.resources，避免在本模块复制其规则
from app.core.resources import resource_snapshot

# 复用真实实现 app.domains.platform.licensing_crypto，避免在本模块复制其规则
from app.domains.platform.licensing_crypto import LicensingError

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditOutboxEvent

# 复用真实实现 app.domains.platform.models.licensing，避免在本模块复制其规则
from app.domains.platform.models.licensing import LicensingInstallation

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import licensing_enforcement as gate

# 复用真实实现 app.domains.platform.services.licensing_service，避免在本模块复制其规则
from app.domains.platform.services.licensing_service import count_enabled_users

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import Issuer

# 复用真实实现 test.unit.test_licensing_p1，避免在本模块复制其规则
from test.unit.test_licensing_p1 import issuer as issuer

# 复用真实实现 test.unit.test_licensing_p2，避免在本模块复制其规则
from test.unit.test_licensing_p2 import install


@pytest.fixture
async def admission_pools(
    tmp_path: Path, issuer: Issuer, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> AsyncIterator[tuple[AsyncEngine, AsyncEngine, async_sessionmaker[AsyncSession]]]:
    """Use file-backed SQLite only for pool scheduling; MySQL isolation has separate integration tests."""
    # 为 admission_pools 准备 metadata 场景数据
    metadata = MetaData()
    # 逐轮处理 此处限定的输入，使 admission_pools 按声明的范围推进
    for name in ("enterprises", "departments", "roles"):
        # 调用 Table 完成 admission_pools 此阶段的边界操作
        Table(name, metadata, Column("id", Integer, primary_key=True))
    # 逐轮处理 User、LicensingInstallation、AuditOutboxEvent，使 admission_pools 按声明的范围推进
    for model in (User, LicensingInstallation, AuditOutboxEvent):
        # 调用 model.__table__.to_metadata 完成 admission_pools 此阶段的边界操作
        model.__table__.to_metadata(metadata)
    # 为 admission_pools 准备 metadata.tables['audit_outbox_events'].c.id.type 场景数据
    metadata.tables["audit_outbox_events"].c.id.type = Integer()
    # 为 admission_pools 准备 url 场景数据
    url = f"sqlite+aiosqlite:///{tmp_path / 'licensing.sqlite'}"
    # 为 admission_pools 准备 main 场景数据
    main = create_async_engine(url, pool_size=request.param, max_overflow=0, pool_timeout=0.2)
    # 为 admission_pools 准备 admission 场景数据
    admission = create_async_engine(url, pool_size=1, max_overflow=0, pool_timeout=2)
    # 逐轮处理 main、admission，使 admission_pools 按声明的范围推进
    for engine in (main, admission):
        # 调用 event.listen 完成 admission_pools 此阶段的边界操作
        event.listen(
            engine.sync_engine, "connect", lambda connection, _record: connection.create_function("CHAR_LENGTH", 1, len)
        )
    # 为 admission_pools 准备 factory 场景数据
    factory = async_sessionmaker(
        main,
        expire_on_commit=False,
        info={"licensing_session_factory": async_sessionmaker(admission, expire_on_commit=False)},
    )
    # 为 admission_pools 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(gate, "get_license_verifier", lambda: issuer.verifier)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 main.begin() 的生命周期内，由上下文完成退出处理
        async with main.begin() as connection:
            # 等待 connection.run_sync 完成 admission_pools 此阶段的边界操作
            await connection.run_sync(metadata.create_all)
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 通过 db.add 维护 admission_pools 的阶段集合，使后续成员处理基于最新状态
            db.add(User(id=1, username="seed", password_hash="test", role="admin", is_active=True))
            # 提交事务，使本次数据库变更生效
            await db.commit()
            # 等待 install 完成 admission_pools 此阶段的边界操作
            await install(db, issuer, components=["reports.delivery_automation"])
        # 向调用方逐项交付 (main, admission, factory)
        yield main, admission, factory
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 admission.dispose 的资源收尾，避免 admission_pools 结束后继续占用该资源
        await admission.dispose()
        # 完成 main.dispose 的资源收尾，避免 admission_pools 结束后继续占用该资源
        await main.dispose()


def select_mysql_admission(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    """Select the production admission branch without changing SQLite's actual SQL dialect."""
    # 为 select_mysql_admission 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(db, "get_bind", lambda: SimpleNamespace(dialect=SimpleNamespace(name="mysql")))


@pytest.mark.parametrize("admission_pools", [1, 3], indirect=True)
async def test_saturated_main_pool_preserves_pending_work(admission_pools, monkeypatch: pytest.MonkeyPatch) -> None:
    """All main slots remain checked out until every guard finishes; pending writes remain caller-owned."""
    # 为 saturated_main_pool_preserves_pending_work 准备 (main, admission, factory) 场景数据
    main, admission, factory = admission_pools
    # 为 saturated_main_pool_preserves_pending_work 准备 barrier 场景数据
    barrier = asyncio.Barrier(main.pool.size())

    # 定义异步函数 worker，接收 number
    async def worker(number: int) -> None:
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 等待 db.execute 完成 worker 此阶段的边界操作
            await db.execute(select(User.id))
            # 为 worker 准备 pending 场景数据
            pending = User(id=100 + number, username=f"pending-{number}", password_hash="test", is_active=True)
            # 通过 db.add 维护 worker 的阶段集合，使后续成员处理基于最新状态
            db.add(pending)
            # 为 worker 准备 transaction 场景数据
            transaction = db.get_transaction()
            # 调用 select_mysql_admission 完成 worker 此阶段的边界操作
            select_mysql_admission(db, monkeypatch)
            # 等待 barrier.wait 完成 worker 此阶段的边界操作
            await barrier.wait()
            # 等待 gate.require_model_inference 完成 worker 此阶段的边界操作
            await gate.require_model_inference(db)
            # 等待 gate.require_report_delivery 完成 worker 此阶段的边界操作
            await gate.require_report_delivery(db)
            # 核对 Await.actions[索引].allowed、Await.actions、gate.get_licensing_capab… 满足 worker 的预期契约
            assert (await gate.get_licensing_capabilities(db)).actions["reports.delivery_automation"].allowed
            # 核对 pending、db.new、transaction、db.get_transaction 满足 worker 的预期契约
            assert pending in db.new and db.get_transaction() is transaction
            # 等待 barrier.wait 完成 worker 此阶段的边界操作
            await barrier.wait()

    # 把资源使用限定在 asyncio.timeout(5), asyncio.TaskGroup() 内，退出时交还上下文管理器收尾
    async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
        # 逐轮处理 range、main.pool.size，使 test_saturated_main_pool_preserves_pending_work 按声明的范围推进
        for number in range(main.pool.size()):
            # 调用 tasks.create_task 完成 test_saturated_main_pool_preserves_pending_work 此阶段的边界操作
            tasks.create_task(worker(number))
    # 核对 main.pool.checkedout、admission.pool.checkedout 满足 saturated_main_pool_preserves_pending_work 的预期契约
    assert main.pool.checkedout() == admission.pool.checkedout() == 0
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as db:
        # 只有一个有效系统管理员，抵扣后为零；未提交账号仍不可见。
        assert await count_enabled_users(db) == 0


# 验证 unconfigured_or_aliased_admission_fails_without_waiting 场景，使用独立测试输入和断言
@pytest.mark.parametrize("admission_pools", [1], indirect=True)
@pytest.mark.parametrize("invalid_factory", ["missing", "same_pool"])
async def test_unconfigured_or_aliased_admission_fails_without_waiting(
    admission_pools, monkeypatch: pytest.MonkeyPatch, invalid_factory: str
) -> None:
    # 为 unconfigured_or_aliased_admission_fails_without_waiting 准备 (main, admission, factory) 场景数据
    main, admission, factory = admission_pools
    # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
    async with factory() as db:
        # 等待 db.execute 完成 test_unconfigured_or_aliased_admission_fails_without_waiting 此阶段的边界操作
        await db.execute(select(User.id))
        # 调用 select_mysql_admission 完成 test_unconfigured_or_aliased_admission_fails_without_waiting 此阶段的边界操作
        select_mysql_admission(db, monkeypatch)
        # 依据 invalid_factory 区分处理路径，保证 test_unconfigured_or_aliased_admission_fails_without_waiting 只执行适用分支
        if invalid_factory == "missing":
            # 记录 test_unconfigured_or_aliased_admission_fails_without_waiting 此路径的可观察结果，供问题定位与运行追踪使用
            db.info.clear()
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 为 unconfigured_or_aliased_admission_fails_without_waiting 准备 db.info['licensing_session_factory'] 场景数据
            db.info["licensing_session_factory"] = async_sessionmaker(main)
        # 把资源使用限定在 asyncio.timeout(0.1) 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(0.1):
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 unconfigured_or_aliased_admission_fails_without_waiting 通过
            with pytest.raises(LicensingError, match="LICENSE_CHECK_UNAVAILABLE"):
                # 等待 gate.require_model_inference 完成 test_unconfigured_or_aliased_admission_fails_without_waiting 此阶段的边…
                await gate.require_model_inference(db)
        # 核对 db.in_transaction、main.pool.checkedout 满足 unconfigured_or_aliased_admission_fails_without_waiting 的预期契约
        assert db.in_transaction() and main.pool.checkedout() == 1
        # 核对 admission.pool.checkedout 满足 unconfigured_or_aliased_admission_fails_without_waiting 的预期契约
        assert admission.pool.checkedout() == 0


# 验证 cancelled_admission_leaves_caller_transaction_usable 场景，使用独立测试输入和断言
@pytest.mark.parametrize("admission_pools", [1], indirect=True)
async def test_cancelled_admission_leaves_caller_transaction_usable(admission_pools, monkeypatch) -> None:
    # 为 cancelled_admission_leaves_caller_transaction_usable 准备 (main, admission, factory) 场景数据
    main, admission, factory = admission_pools
    # 把资源使用限定在 factory(), admission.connect() 内，退出时交还上下文管理器收尾
    async with factory() as db, admission.connect():
        # 等待 db.execute 完成 test_cancelled_admission_leaves_caller_transaction_usable 此阶段的边界操作
        await db.execute(select(User.id))
        # 调用 select_mysql_admission 完成 test_cancelled_admission_leaves_caller_transaction_usable 此阶段的边界操作
        select_mysql_admission(db, monkeypatch)
        # 为 cancelled_admission_leaves_caller_transaction_usable 准备 checking 场景数据
        checking = asyncio.create_task(gate.require_model_inference(db))
        # 等待 asyncio.sleep 完成 test_cancelled_admission_leaves_caller_transaction_usable 此阶段的边界操作
        await asyncio.sleep(0)
        # 调用 checking.cancel 完成 test_cancelled_admission_leaves_caller_transaction_usable 此阶段的边界操作
        checking.cancel()
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancelled_admission_leaves_caller_transaction_usable 通过
        with pytest.raises(asyncio.CancelledError):
            # 求值 await checking
            await checking
        # 核对 db.in_transaction 满足 cancelled_admission_leaves_caller_transaction_usable 的预期契约
        assert db.in_transaction()
        # 核对 db.scalar、select、User.id 满足 cancelled_admission_leaves_caller_transaction_usable 的预期契约
        assert await db.scalar(select(User.id)) == 1
        # 核对 main.pool.checkedout、admission.pool.checkedout 满足 cancelled_admission_leaves_caller_transaction_usable 的预期…
        assert main.pool.checkedout() == admission.pool.checkedout() == 1
    # 核对 main.pool.checkedout、admission.pool.checkedout 满足 cancelled_admission_leaves_caller_transaction_usable 的预期契约
    assert main.pool.checkedout() == admission.pool.checkedout() == 0


# 验证 minimum_connection_budget_reserves_admission 场景，使用独立测试输入和断言
@pytest.mark.parametrize("role", ["management", "gateway", "audit", "poller", "audit-consumer"])
@pytest.mark.parametrize("reserved", [1, 2])
def test_minimum_connection_budget_reserves_admission(role: str, reserved: int) -> None:
    audit_reservation = 1 if role == "gateway" else 0
    role_prefix = role.upper().replace("-", "_")
    config = Settings(
        _env_file=None,
        DB_POOL_SIZE=reserved + 2,
        DB_MAX_OVERFLOW=0,
        REQUEST_AUDIT_DB_POOL_SIZE=1,
        POLLER_DB_POOL_SIZE=reserved + 1,
        POLLER_DB_MAX_OVERFLOW=0,
        LICENSING_DB_POOL_SIZE=reserved,
        **{
            f"{role_prefix}_DB_POOL_SIZE": reserved + audit_reservation + 1,
            f"{role_prefix}_DB_MAX_OVERFLOW": 0,
        } if role != "poller" else {},
    )
    budget = config.database_pool_budget(role, separate_audit=True, separate_licensing=True)
    assert (budget.main_size, budget.main_overflow, budget.licensing_size) == (1, 0, reserved)
    assert budget.audit_size == audit_reservation
    assert budget.total == reserved + audit_reservation + 1



# 验证 insufficient_connection_budget_is_rejected_at_startup 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    "overrides",
    [
        {"DB_POOL_SIZE": 2, "DB_MAX_OVERFLOW": 0, "REQUEST_AUDIT_DB_POOL_SIZE": 1},
        {"POLLER_DB_POOL_SIZE": 1, "POLLER_DB_MAX_OVERFLOW": 0},
    ],
)
def test_insufficient_connection_budget_is_rejected_at_startup(overrides: dict) -> None:
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 insufficient_connection_budget_is_rejected_at_startup 通过
    with pytest.raises(ValueError, match="LICENSING_DB_POOL_SIZE"):
        # 调用 Settings 完成 test_insufficient_connection_budget_is_rejected_at_startup 此阶段的边界操作
        Settings(_env_file=None, LICENSING_DB_POOL_SIZE=1, **overrides)


# 验证 resource_totals_include_admission_without_querying_it 场景，使用独立测试输入和断言
@pytest.mark.parametrize("admission_pools", [1], indirect=True)
async def test_resource_totals_include_admission_without_querying_it(admission_pools) -> None:
    # 为 resource_totals_include_admission_without_querying_it 准备 (main, admission, _factory) 场景数据
    main, admission, _factory = admission_pools
    # 为 resource_totals_include_admission_without_querying_it 准备 config 场景数据
    config = Settings(_env_file=None, POLLER_DB_POOL_SIZE=2, POLLER_DB_MAX_OVERFLOW=0)
    # 把资源使用限定在 main.connect(), admission.connect() 内，退出时交还上下文管理器收尾
    async with main.connect(), admission.connect():
        # 为 resource_totals_include_admission_without_querying_it 准备 snapshot 场景数据
        snapshot = resource_snapshot("poller", config, main, licensing_engine=admission)
        # 核对 snapshot 满足 resource_totals_include_admission_without_querying_it 的预期契约
        assert snapshot["database_pool"]["checked_out"] == 2
        # 核对 snapshot 满足 resource_totals_include_admission_without_querying_it 的预期契约
        assert snapshot["database_pool"]["configured_max"] == 2
        # 核对 snapshot 满足 resource_totals_include_admission_without_querying_it 的预期契约
        assert snapshot["database_pools"]["licensing"]["checked_out"] == 1
