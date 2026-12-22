"""Real MySQL audit isolation under saturation, redelivery and borrow cancellation."""

# 所有连接都来自本测试拥有的临时 mysqld，不读取或操作部署数据库。
import asyncio

# 装配 AsyncIterator, Iterator 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator, Iterator

# 装配 AsyncExitStack 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
from contextlib import AsyncExitStack

# 装配 dataclass 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
from dataclasses import dataclass

# 装配 json 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 SimpleNamespace 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 uuid4 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_request_audit_pool_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import func, select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.core，避免在本模块复制其规则
from app.core import database

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry, RequestAuditEvent

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql


# 显式开关仅授权启动临时实例；不提供连接已有 MySQL 的回退路径。
pytestmark = pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned isolated MySQL")


@dataclass
class AuditPools:
    """Own the bounded engines and production-compatible session factories for one case."""

    # 对照组写池与主池是同一引擎，候选组则各保留一个槽位，总预算均为两个。
    main: AsyncEngine
    # 固定 writer 的字段类型边界，供构造与后续校验保持一致
    writer: AsyncEngine
    # 固定 main_sessions 的字段类型边界，供构造与后续校验保持一致
    main_sessions: async_sessionmaker[AsyncSession]
    # 固定 writer_sessions 的字段类型边界，供构造与后续校验保持一致
    writer_sessions: async_sessionmaker[AsyncSession]
    # 固定 separate 的字段类型边界，供构造与后续校验保持一致
    separate: bool


@pytest.fixture(scope="module")
def audit_mysql_url() -> Iterator[URL]:
    """Yield an endpoint only after the helper verifies its temporary data directory."""
    # 模块共用临时进程，每个用例另建随机 schema，失败时也由所有者关闭和清理。
    with owned_mysql("BUSTOKEN_AUDIT_POOL_TEST_PASSWORD") as endpoint:
        # 向调用方逐项交付 URL.create('mysql+aiomysql', username=endpoint.user, host=endpoint.host, port=end…
        yield URL.create("mysql+aiomysql", username=endpoint.user, host=endpoint.host, port=endpoint.port)


@pytest.fixture
async def audit_pools(
    audit_mysql_url: URL, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> AsyncIterator[AuditPools]:
    """Build the actual production engine settings against an owned empty schema."""
    # schema 名完全由测试生成；创建用连接在计量池饱和前关闭。
    schema = "mysql02_" + uuid4().hex
    # 为 audit_pools 准备 administrator 场景数据
    administrator = create_async_engine(audit_mysql_url)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 administrator.begin() 的生命周期内，由上下文完成退出处理
        async with administrator.begin() as connection:
            # 等待 connection.execute 完成 audit_pools 此阶段的边界操作
            await connection.execute(text(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4"))
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 administrator.dispose 的资源收尾，避免 audit_pools 结束后继续占用该资源
        await administrator.dispose()
    # 使用生产构造器保留 UTC、驱动和日志行为，连接 URL 仅指向已证明归属的实例。
    monkeypatch.setattr(
        database,
        "settings",
        SimpleNamespace(
            database_url=audit_mysql_url.set(database=schema),
            DB_POOL_RECYCLE=3600,
            SQL_ECHO=False,
            DEBUG=True,
            PERFORMANCE_OBSERVATION_ENABLED=False,
        ),
    )
    # 为 audit_pools 准备 separate 场景数据
    separate = bool(getattr(request, "param", True))
    # 为 audit_pools 准备 main 场景数据
    main = database._create_database_engine(1 if separate else 2, 0, 0.1)
    # 为 audit_pools 准备 writer 场景数据
    writer = database._create_database_engine(1, 0, 0.1) if separate else main
    # 为 audit_pools 准备 main_sessions 场景数据
    main_sessions = async_sessionmaker(main, class_=database.EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 为 audit_pools 准备 writer_sessions 场景数据
    writer_sessions = async_sessionmaker(writer, class_=database.EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 main.begin() 的生命周期内，由上下文完成退出处理
        async with main.begin() as connection:
            # 表使用真实 ORM 定义，当前读/唯一键/回滚均由 MySQL 执行。
            for model in (RequestAuditEvent, RequestAuditEntry):
                # 等待 connection.run_sync 完成 audit_pools 此阶段的边界操作
                await connection.run_sync(model.__table__.create)
            # 核对 connection.scalar、text 满足 audit_pools 的预期契约
            assert await connection.scalar(text("SELECT @@transaction_isolation")) == "REPEATABLE-READ"
        # 为 audit_pools 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "async_session", main_sessions)
        # 为 audit_pools 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "request_audit_session", writer_sessions)
        # 为 audit_pools 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_DB_TIMEOUT_SECONDS", 1.0)
        # 为 audit_pools 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
        # 向调用方逐项交付 AuditPools(main, writer, main_sessions, writer_sessions, separate)
        yield AuditPools(main, writer, main_sessions, writer_sessions, separate)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 对照组同一引擎只关闭一次；候选组任何结果都释放两个池。
        if writer is not main:
            # 完成 writer.dispose 的资源收尾，避免 audit_pools 结束后继续占用该资源
            await writer.dispose()
        # 完成 main.dispose 的资源收尾，避免 audit_pools 结束后继续占用该资源
        await main.dispose()


def new_audit_context() -> audit.AuditContext:
    """Create synthetic request metadata with no API key, request body or response payload."""
    # 固定 UTC 时间只用于可重放样本，运行阶段与序号仍由真实 emit 推进。
    return audit.AuditContext(
        {
            "id": uuid4().hex,
            "sequence": 0,
            "enterprise_id": 7,
            "protocol": "openai_chat",
            "stage": "received",
            "status": "started",
            "created_at": "2026-09-26T00:00:00",
            "updated_at": "2026-09-26T00:00:00",
        }
    )


@pytest.mark.parametrize("audit_pools", [False, True], indirect=True, ids=["shared-budget-two", "split-budget-two"])
async def test_full_main_pool_preserves_rejection_audit(
    audit_pools: AuditPools, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With the same total limit, audit commits only when its reserved slot is independent."""
    # 持有全部主池槽位，精确复现准入占着连接再等待审计借连接的前置条件。
    pools, context = audit_pools, new_audit_context()
    # 为 full_main_pool_preserves_rejection_audit 准备 token 场景数据
    token = audit.current.set(context)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 AsyncExitStack() 内，退出时交还上下文管理器收尾
        async with AsyncExitStack() as stack:
            # 逐轮处理 range、pools.separate，使 test_full_main_pool_preserves_rejection_audit 按声明的范围推进
            for _ in range(1 if pools.separate else 2):
                # 为 full_main_pool_preserves_rejection_audit 准备 outer 场景数据
                outer = await stack.enter_async_context(pools.main_sessions())
                # 等待 outer.execute 完成 test_full_main_pool_preserves_rejection_audit 此阶段的边界操作
                await outer.execute(text("SELECT 1"))
            # 等待 audit.emit 完成 test_full_main_pool_preserves_rejection_audit 此阶段的边界操作
            await audit.emit(stage="content", status="rejected", reason="content_rejected")
            # 主池仍被外层持有；新实现须在它们释放之前完成独立审计提交。
            assert pools.main.pool.checkedout() == (1 if pools.separate else 2)
            # 为 full_main_pool_preserves_rejection_audit 准备 spooled 场景数据
            spooled = list((tmp_path / "spool").glob("*.json"))
            # 核对 len、spooled、pools.separate 满足 full_main_pool_preserves_rejection_audit 的预期契约
            assert len(spooled) == (0 if pools.separate else 1)
            # 核对 context.recording_failed 满足 full_main_pool_preserves_rejection_audit 的预期契约
            assert context.recording_failed is False
            # 依据 pools.separate 区分处理路径，保证 test_full_main_pool_preserves_rejection_audit 只执行适用分支
            if pools.separate:
                # 将数据库操作限定在 pools.writer_sessions() 的生命周期内，由上下文完成退出处理
                async with pools.writer_sessions() as reader:
                    # 为 full_main_pool_preserves_rejection_audit 准备 row 场景数据
                    row = await reader.get(RequestAuditEvent, (context.snapshot["id"], 1))
                    # 核对 row、row.snapshot 满足 full_main_pool_preserves_rejection_audit 的预期契约
                    assert row is not None and row.snapshot["status"] == "rejected"
        # 模拟 Poller 角色的工厂别名：spool 重放与投影都在其原主池执行。
        monkeypatch.setattr(audit, "request_audit_session", pools.main_sessions)
        # 为 full_main_pool_preserves_rejection_audit 准备 counts 场景数据
        counts = await audit.run_request_audit_pass()
        # 核对 counts、pools.separate 满足 full_main_pool_preserves_rejection_audit 的预期契约
        assert counts["recovered"] == (0 if pools.separate else 1)
        # 核对 counts 满足 full_main_pool_preserves_rejection_audit 的预期契约
        assert counts["projected"] == 1
        # 将数据库操作限定在 pools.main_sessions() 的生命周期内，由上下文完成退出处理
        async with pools.main_sessions() as reader:
            # 为 full_main_pool_preserves_rejection_audit 准备 entry 场景数据
            entry = await reader.get(RequestAuditEntry, context.snapshot["id"])
            # 核对 entry、entry.sequence、entry.status、entry.reason 满足 full_main_pool_preserves_rejection_audit 的预期契约
            assert entry is not None and (entry.sequence, entry.status, entry.reason) == (
                1,
                "rejected",
                "content_rejected",
            )
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 audit.current.reset 完成 test_full_main_pool_preserves_rejection_audit 此阶段的边界操作
        audit.current.reset(token)
    # 核对 pools.main.pool.checkedout、pools.writer.pool.checkedout 满足 full_main_pool_preserves_rejection_audit 的预期契约
    assert pools.main.pool.checkedout() == pools.writer.pool.checkedout() == 0


async def test_audit_pool_saturation_recovers_without_changing_idempotency(
    audit_pools: AuditPools, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Audit pressure falls back durably, leaves main capacity usable and preserves sequence semantics."""
    # 专用池占满不会借用业务额度；同一条事件恢复后必须保留幂等/冲突判断。
    pools, context = audit_pools, new_audit_context()
    # 为 audit_pool_saturation_recovers_without_changing_idempotency 准备 context.snapshot['trace_id'] 场景数据
    context.snapshot["trace_id"] = uuid4().hex
    # 为 audit_pool_saturation_recovers_without_changing_idempotency 准备 token 场景数据
    token = audit.current.set(context)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 pools.writer_sessions() 的生命周期内，由上下文完成退出处理
        async with pools.writer_sessions() as held:
            # 等待 held.execute 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
            await held.execute(text("SELECT 1"))
            # 等待 audit.emit 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
            await audit.emit(stage="ip_policy")
            # 核对 len、list、BinOp.glob、tmp_path 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
            assert len(list((tmp_path / "spool").glob("*.json"))) == 1
            # 将数据库操作限定在 pools.main_sessions() 的生命周期内，由上下文完成退出处理
            async with pools.main_sessions() as business:
                # 核对 business.scalar、text 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
                assert await business.scalar(text("SELECT 1")) == 1
        # 重送实际持久交接的完整源；context.snapshot 不包含不可变 _delivery 元数据。
        (spool_path,) = (tmp_path / "spool").glob("*.json")
        # 恢复 original 的结构化输入，后续逻辑只处理解析后的数据形状
        original = json.loads(spool_path.read_text(encoding="utf-8"))
        # 核对 context.snapshot、key、value、original.items 满足 audit_pool_saturation_recovers_without_changing_idempotency 的…
        assert {key: value for key, value in original.items() if key != "_delivery"} == context.snapshot
        # 为 audit_pool_saturation_recovers_without_changing_idempotency 准备 delivery 场景数据
        delivery = original["_delivery"]
        # 核对 delivery 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert delivery["schema_version"] == 1
        # 核对 delivery、context.snapshot 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert delivery["event_id"] == f"{context.snapshot['id']}:1"
        # 核对 delivery 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert delivery["event_type"] == "request.stage"
        # 核对 delivery、context.snapshot 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert delivery["trace_id"] == context.snapshot["trace_id"]
        # 核对 delivery 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert delivery["trace_missing"] is False
        # 核对 delivery 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert delivery["recording"] == {
            "gap_count": 0,
            "first_gap_sequence": None,
            "last_gap_sequence": None,
            "complete": True,
        }
        # 为 audit_pool_saturation_recovers_without_changing_idempotency 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "request_audit_session", pools.main_sessions)
        # 核对 audit.run_request_audit_pass 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert (await audit.run_request_audit_pass())["recovered"] == 1
        # 核对 list、BinOp.glob、tmp_path 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
        assert list((tmp_path / "spool").glob("*.json")) == []
        # 相同载荷重送成功，不同载荷同序号仍抛原唯一键冲突，不覆盖原事实。
        await audit.persist(original)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audit_pool_saturation_recovers_without_changing_idempotency 通过
        with pytest.raises(IntegrityError):
            # 等待 audit.persist 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
            await audit.persist({**original, "stage": "conflicting"})
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 audit_pool_saturation_recovers_without_changing_idempotency 通过
        with pytest.raises(IntegrityError):
            # 等待 audit.persist 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
            await audit.persist({**original, "_delivery": {**delivery, "trace_id": "conflicting-trace"}})
        # 等待 audit.emit 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
        await audit.emit(stage="finished", status="completed")
        # 等待 audit.run_request_audit_pass 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
        await audit.run_request_audit_pass()
        # 等待 audit.persist 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
        await audit.persist(original)
        # 等待 audit.run_request_audit_pass 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
        await audit.run_request_audit_pass()
        # 将数据库操作限定在 pools.main_sessions() 的生命周期内，由上下文完成退出处理
        async with pools.main_sessions() as reader:
            # 为 audit_pool_saturation_recovers_without_changing_idempotency 准备 source 场景数据
            source = await reader.get(RequestAuditEvent, (original["id"], original["sequence"]))
            # 核对 source、source.snapshot、original 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
            assert source is not None and source.snapshot == original
            # 为 audit_pool_saturation_recovers_without_changing_idempotency 准备 entry 场景数据
            entry = await reader.get(RequestAuditEntry, context.snapshot["id"])
            # 核对 entry、entry.sequence、entry.status 满足 audit_pool_saturation_recovers_without_changing_idempotency 的预期契约
            assert entry is not None and (entry.sequence, entry.status) == (2, "completed")
            # 核对 reader.scalar、select(…).select_from、RequestAuditEvent、select、fun… 满足 audit_pool_saturation_recovers_wi…
            assert await reader.scalar(select(func.count()).select_from(RequestAuditEvent)) == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 audit.current.reset 完成 test_audit_pool_saturation_recovers_without_changing_idempotency 此阶段的边界操作
        audit.current.reset(token)
    # 核对 pools.main.pool.checkedout、pools.writer.pool.checkedout 满足 audit_pool_saturation_recovers_without_changing_ide…
    assert pools.main.pool.checkedout() == pools.writer.pool.checkedout() == 0


async def test_repeated_borrow_cancellation_preserves_original_outcome(
    audit_pools: AuditPools, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Cancelling an audit pool waiter does not swallow cancellation or consume extra slots."""
    # 屏障只定位借池阶段，测试不声称覆盖驱动执行/提交期间的 MYSQL-04 清理竞态。
    pools, context = audit_pools, new_audit_context()
    # 为 repeated_borrow_cancellation_preserves_original_outcome 准备 started 场景数据
    started = asyncio.Event()
    # 为 repeated_borrow_cancellation_preserves_original_outcome 准备 original_persist 场景数据
    original_persist = audit.persist

    async def observed_persist(snapshot: dict) -> None:
        """Signal the real persistence entry before it waits for the occupied audit pool."""
        # 调用 started.set 完成 observed_persist 此阶段的边界操作
        started.set()
        # 等待 original_persist 完成 observed_persist 此阶段的边界操作
        await original_persist(snapshot)

    # 为 repeated_borrow_cancellation_preserves_original_outcome 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "persist", observed_persist)
    # 为 repeated_borrow_cancellation_preserves_original_outcome 准备 token 场景数据
    token = audit.current.set(context)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 pools.main_sessions(), pools.writer_sessions() 的生命周期内，由上下文完成退出处理
        async with pools.main_sessions() as outer, pools.writer_sessions() as held:
            # 等待 outer.execute 完成 test_repeated_borrow_cancellation_preserves_original_outcome 此阶段的边界操作
            await outer.execute(text("SELECT 1"))
            # 等待 held.execute 完成 test_repeated_borrow_cancellation_preserves_original_outcome 此阶段的边界操作
            await held.execute(text("SELECT 1"))
            # 逐轮处理 range，使 test_repeated_borrow_cancellation_preserves_original_outcome 按声明的范围推进
            for _ in range(3):
                # 通过 started.clear 维护 test_repeated_borrow_cancellation_preserves_original_outcome 的阶段集合，使后续成员处理基于最新状态
                started.clear()
                # 为 repeated_borrow_cancellation_preserves_original_outcome 准备 waiter 场景数据
                waiter = asyncio.create_task(audit.emit(stage="scope"))
                # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
                try:
                    # 等待 asyncio.wait_for 完成 test_repeated_borrow_cancellation_preserves_original_outcome 此阶段的边界操作
                    await asyncio.wait_for(started.wait(), 1)
                    # 调用 waiter.cancel 完成 test_repeated_borrow_cancellation_preserves_original_outcome 此阶段的边界操作
                    waiter.cancel()
                    # 核对此路径按约定抛出异常，避免把无错误返回误判为 repeated_borrow_cancellation_preserves_original_outcome 通过
                    with pytest.raises(asyncio.CancelledError):
                        # 求值 await waiter
                        await waiter
                    # 核对 pools.main.pool.checkedout、pools.writer.pool.checkedout 满足 repeated_borrow_cancellation_preser…
                    assert pools.main.pool.checkedout() == pools.writer.pool.checkedout() == 1
                # 无论前面成功或失败，均执行此处的最终收尾
                finally:
                    # 断言失败时也终止本测试创建的任务，防止它带着会话跑进下一个用例。
                    waiter.cancel()
                    # 等待 asyncio.gather 完成 test_repeated_borrow_cancellation_preserves_original_outcome 此阶段的边界操作
                    await asyncio.gather(waiter, return_exceptions=True)
        # 核对 pools.main.pool.checkedout、pools.writer.pool.checkedout 满足 repeated_borrow_cancellation_preserves_original…
        assert pools.main.pool.checkedout() == pools.writer.pool.checkedout() == 0
        # 核对 list、BinOp.glob、tmp_path 满足 repeated_borrow_cancellation_preserves_original_outcome 的预期契约
        assert list((tmp_path / "spool").glob("*.json")) == []
        # 取消没有破坏下一次借用；原语义仍允许阶段序号跳过未持久化的取消操作。
        await audit.emit(stage="content")
        # 将数据库操作限定在 pools.writer_sessions() 的生命周期内，由上下文完成退出处理
        async with pools.writer_sessions() as reader:
            # 为 repeated_borrow_cancellation_preserves_original_outcome 准备 row 场景数据
            row = await reader.get(RequestAuditEvent, (context.snapshot["id"], 4))
            # 核对 row 满足 repeated_borrow_cancellation_preserves_original_outcome 的预期契约
            assert row is not None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 audit.current.reset 完成 test_repeated_borrow_cancellation_preserves_original_outcome 此阶段的边界操作
        audit.current.reset(token)
