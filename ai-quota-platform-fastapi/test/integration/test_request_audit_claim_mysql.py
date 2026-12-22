"""Real InnoDB audit claims must not block unrelated arrivals or regress snapshots."""

# Each module owns its server; each case owns a fresh schema and task barriers.
import asyncio

# 装配 Iterator 依赖，使 test_request_audit_claim_mysql 使用标准接口完成其职责
from collections.abc import Iterator

# 装配 os 依赖，使 test_request_audit_claim_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_request_audit_claim_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 Any, cast 依赖，使 test_request_audit_claim_mysql 使用标准接口完成其职责
from typing import Any, cast

# 装配 uuid4 依赖，使 test_request_audit_claim_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_request_audit_claim_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Table, select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry as Entry

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Event

# 复用真实实现 app.domains.integrations.request_audit_projection，避免在本模块复制其规则
from app.domains.integrations.request_audit_projection import project_snapshot

# 复用真实实现 test.support.recovery_mysql，避免在本模块复制其规则
from test.support.recovery_mysql import owned_mysql


# Never fall back to configured application databases when the isolated suite is disabled.
pytestmark = pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned MySQL")


@pytest.fixture(scope="module")
def audit_mysql_url() -> Iterator[URL]:
    """Expose only a verified owned MySQL endpoint to these concurrency cases."""
    # The shared helper validates process/datadir ownership before shutting down its server.
    with owned_mysql("BUSTOKEN_AUDIT_CLAIM_TEST_PASSWORD") as endpoint:
        # 向调用方逐项交付 URL.create('mysql+aiomysql', username=endpoint.user, host=endpoint.host, port=end…
        yield URL.create("mysql+aiomysql", username=endpoint.user, host=endpoint.host, port=endpoint.port)


def snapshot(identity: str, sequence: int = 1) -> dict[str, Any]:
    """Build complete harmless metadata with distinguishable sequence-dependent state."""
    # No customer identity, access key, prompt or response body enters this fixture.
    return {
        "id": identity,
        "sequence": sequence,
        "enterprise_id": 7,
        "protocol": "openai_chat",
        "stage": "finished",
        "status": "completed" if sequence > 1 else "started",
        "created_at": "2026-09-27T00:00:00",
        "updated_at": f"2026-09-27T00:00:0{sequence}",
    }


async def create_schema(url: URL) -> URL:
    """Create a unique test schema on the owned server with production audit tables."""
    # Identifiers are generated internally and never contain user-controlled SQL.
    name = "audit_claim_" + uuid4().hex
    # 为 create_schema 准备 engine 场景数据
    engine = create_async_engine(url)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将数据库操作限定在 engine.begin() 的生命周期内，由上下文完成退出处理
        async with engine.begin() as db:
            # 等待 db.execute 完成 create_schema 此阶段的边界操作
            await db.execute(text(f"CREATE DATABASE {name}"))
            # 等待 db.execute 完成 create_schema 此阶段的边界操作
            await db.execute(text(f"USE {name}"))
            # 等待 db.run_sync 完成 create_schema 此阶段的边界操作
            await db.run_sync(cast(Table, Event.__table__).create)
            # 等待 db.run_sync 完成 create_schema 此阶段的边界操作
            await db.run_sync(cast(Table, Entry.__table__).create)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 create_schema 结束后继续占用该资源
        await engine.dispose()
    # 将 url.set、name 交还调用方，作为 create_schema 的处理结果
    return url.set(database=name)


@pytest.mark.parametrize(
    ("stage", "count", "existing_sequence"),
    [
        ("discovery", 0, None),
        ("claim", 1, 0),
        ("claim", 2, 0),
        ("claim", 1, 3),
        ("projection", 1, None),
        # Hold the real set acknowledgement open to detect any new pending-index/gap locking.
        ("ack", 2, 0),
    ],
)
async def test_consumer_does_not_lock_fresh_arrival_range(
    audit_mysql_url: URL,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    stage: str,
    count: int,
    existing_sequence: int | None,
) -> None:
    """Hold the real consumer at each ownership boundary while an unrelated writer commits."""
    # Deliberately pause an empty read too: a diagnostic hold must still not acquire an insert-blocking gap.
    gate, release = asyncio.Event(), asyncio.Event()
    # 为 consumer_does_not_lock_fresh_arrival_range 准备 consumer 场景数据
    consumer: asyncio.Task | None = None

    async def pause() -> None:
        """Pause the consumer only once; producer sessions always execute normally."""
        # The task identity excludes fixture setup and concurrent arrivals from the barrier.
        if asyncio.current_task() is consumer and not gate.is_set():
            # 调用 gate.set 完成 pause 此阶段的边界操作
            gate.set()
            # 等待 release.wait 完成 pause 此阶段的边界操作
            await release.wait()

    class BarrierSession(AsyncSession):
        """Observe completed real statements without changing their results or transactions."""

        # 定义异步函数 execute，接收 self, statement
        async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
            # Candidate SELECT and conditional projection INSERT expose separate lock domains.
            result = await super().execute(statement, *args, **kwargs)
            # A batched UPDATE must not lock the unrelated arrival range while its transaction remains open.
            if (
                stage == "ack"
                and getattr(statement, "is_update", False)
                and statement.table.name == Event.__tablename__
            ):
                # 等待 pause 完成 execute 此阶段的边界操作
                await pause()
            # 按此处筛选与映射规则准备 entities，限定后续处理的数据范围
            entities = {item.get("entity") for item in getattr(statement, "column_descriptions", [])}
            # 依据 stage、Event、entities、getattr、statement 区分处理路径，保证 execute 只执行适用分支
            if stage == "discovery" and Event in entities and getattr(statement, "_for_update_arg", None) is None:
                # 等待 pause 完成 execute 此阶段的边界操作
                await pause()
            # 依据 stage、getattr、statement、statement.table.name、Entry.__tablename__ 区分处理路径，保证 execute 只执行适用分支
            if (
                stage == "projection"
                and getattr(statement, "is_insert", False)
                and statement.table.name == Entry.__tablename__
            ):
                # 等待 pause 完成 execute 此阶段的边界操作
                await pause()
            # 将 result 交还调用方，作为 execute 的处理结果
            return result

        # 定义异步函数 scalar，接收 self, statement
        async def scalar(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
            # Primary-key claim remains held until the separate producer has been observed.
            result = await super().scalar(statement, *args, **kwargs)
            # 按此处筛选与映射规则准备 entities，限定后续处理的数据范围
            entities = {item.get("entity") for item in getattr(statement, "column_descriptions", [])}
            # 依据 stage、Event、entities 区分处理路径，保证 scalar 只执行适用分支
            if stage == "claim" and Event in entities:
                # 等待 pause 完成 scalar 此阶段的边界操作
                await pause()
            # 将 result 交还调用方，作为 scalar 的处理结果
            return result

    # REPEATABLE READ is part of the regression; lowering isolation would conceal the original gap locks.
    engine = create_async_engine(await create_schema(audit_mysql_url), isolation_level="REPEATABLE READ")
    # 为 consumer_does_not_lock_fresh_arrival_range 准备 factory 场景数据
    factory = async_sessionmaker(engine, class_=BarrierSession, expire_on_commit=False)
    # 为 consumer_does_not_lock_fresh_arrival_range 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", factory)
    # 为 consumer_does_not_lock_fresh_arrival_range 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 consumer_does_not_lock_fresh_arrival_range 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 consumer_does_not_lock_fresh_arrival_range 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "AUDIT_OUTBOX_BATCH_SIZE", 2)
    # 为 consumer_does_not_lock_fresh_arrival_range 准备 producer 场景数据
    producer: asyncio.Task | None = None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Pre-existing projections isolate event-claim ranges; one case deliberately starts without a projection.
        for index in range(count):
            # 为 consumer_does_not_lock_fresh_arrival_range 准备 values 场景数据
            values = snapshot(f"a{index:031d}")
            # 等待 audit.persist 完成 test_consumer_does_not_lock_fresh_arrival_range 此阶段的边界操作
            await audit.persist(values)
            # 依据 existing_sequence 区分处理路径，保证 test_consumer_does_not_lock_fresh_arrival_range 只执行适用分支
            if existing_sequence is not None:
                # 将数据库操作限定在 factory(), db.begin() 的生命周期内，由上下文完成退出处理
                async with factory() as db, db.begin():
                    # 等待 project_snapshot 完成 test_consumer_does_not_lock_fresh_arrival_range 此阶段的边界操作
                    await project_snapshot(db, snapshot(values["id"], existing_sequence))
        # 为 consumer_does_not_lock_fresh_arrival_range 准备 consumer 场景数据
        consumer = asyncio.create_task(audit.run_request_audit_pass())
        # 等待 asyncio.wait_for 完成 test_consumer_does_not_lock_fresh_arrival_range 此阶段的边界操作
        await asyncio.wait_for(gate.wait(), 5)

        async def fresh_writer() -> None:
            """Commit in the table whose missing-range lock the case isolates."""
            # Projection-only writes distinguish the absent-entry gap from event queue locks.
            if stage == "projection":
                # 将数据库操作限定在 factory(), db.begin() 的生命周期内，由上下文完成退出处理
                async with factory() as db, db.begin():
                    # 等待 project_snapshot 完成 fresh_writer 此阶段的边界操作
                    await project_snapshot(db, snapshot("z" * 32))
            # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
            else:
                # 等待 audit.persist 完成 fresh_writer 此阶段的边界操作
                await audit.persist(snapshot("z" * 32))

        # 为 consumer_does_not_lock_fresh_arrival_range 准备 producer 场景数据
        producer = asyncio.create_task(fresh_writer())
        # 为 consumer_does_not_lock_fresh_arrival_range 准备 (done, _) 场景数据
        done, _ = await asyncio.wait({producer}, timeout=1)
        # Release even on a regression, so a failed assertion does not abandon a database operation.
        independent = producer in done
        # 调用 release.set 完成 test_consumer_does_not_lock_fresh_arrival_range 此阶段的边界操作
        release.set()
        # 等待 asyncio.wait_for 完成 test_consumer_does_not_lock_fresh_arrival_range 此阶段的边界操作
        await asyncio.wait_for(asyncio.gather(consumer, producer), 5)
        # 核对 independent 满足 consumer_does_not_lock_fresh_arrival_range 的预期契约
        assert independent, "Consumer ownership blocked an unrelated durable arrival"
        # 依据 existing_sequence 区分处理路径，保证 test_consumer_does_not_lock_fresh_arrival_range 只执行适用分支
        if existing_sequence == 3:
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as db:
                # 为 consumer_does_not_lock_fresh_arrival_range 准备 row 场景数据
                row = await db.get(Entry, "a" + "0" * 31)
                # 核对 row、row.sequence、row.status 满足 consumer_does_not_lock_fresh_arrival_range 的预期契约
                assert row is not None and row.sequence == 3 and row.status == "completed"
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Every started task is reaped before pool disposal and the owned server's final shutdown.
        release.set()
        # 等待 asyncio.gather 完成 test_consumer_does_not_lock_fresh_arrival_range 此阶段的边界操作
        await asyncio.gather(*(task for task in (consumer, producer) if task is not None), return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_consumer_does_not_lock_fresh_arrival_range 结束后继续占用该资源
        await engine.dispose()


async def test_projection_and_event_marks_rollback_together(
    audit_mysql_url: URL,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A later failure cannot publish a partial projection batch or lose its retryable events."""
    # Both writes use the real public audit entry point on a fresh schema.
    engine = create_async_engine(await create_schema(audit_mysql_url))
    # 为 projection_and_event_marks_rollback_together 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 为 projection_and_event_marks_rollback_together 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", factory)
    # 为 projection_and_event_marks_rollback_together 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 projection_and_event_marks_rollback_together 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 projection_and_event_marks_rollback_together 准备 original 场景数据
    original = audit.project_snapshots
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 audit.persist 完成 test_projection_and_event_marks_rollback_together 此阶段的边界操作
        await audit.persist(snapshot("a" * 32))
        # 等待 audit.persist 完成 test_projection_and_event_marks_rollback_together 此阶段的边界操作
        await audit.persist(snapshot("b" * 32))

        async def fail_second(db: AsyncSession, values: list[dict[str, Any]]) -> None:
            """Fail after the real batch write, so rollback covers already executed SQL."""
            # The caller still owns one transaction around all projections and acknowledgements.
            await original(db, values)
            # 用 any、value、values 守住此处前置约束，不满足合法路径时立即拒绝继续
            if any(value["id"] == "b" * 32 for value in values):
                # 终止 fail_second 此条失败路径，将异常交给调用方决定后续处理
                raise RuntimeError("injected_projection_failure")

        # 为 projection_and_event_marks_rollback_together 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "project_snapshots", fail_second)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 projection_and_event_marks_rollback_together 通过
        with pytest.raises(RuntimeError, match="injected_projection_failure"):
            # 等待 audit.run_request_audit_pass 完成 test_projection_and_event_marks_rollback_together 此阶段的边界操作
            await audit.run_request_audit_pass()
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 核对 Await.all、db.scalars、select、Entry 满足 projection_and_event_marks_rollback_together 的预期契约
            assert not (await db.scalars(select(Entry))).all()
            # 按查询约定提取 events，让后续逻辑区分空结果和实际记录
            events = (await db.scalars(select(Event))).all()
            # 核对 all、len、events、row.projected_at 满足 projection_and_event_marks_rollback_together 的预期契约
            assert len(events) == 2 and all(row.projected_at is None for row in events)
        # A subsequent ordinary pass recovers the unchanged immutable deliveries.
        monkeypatch.setattr(audit, "project_snapshots", original)
        # 核对 audit.run_request_audit_pass 满足 projection_and_event_marks_rollback_together 的预期契约
        assert (await audit.run_request_audit_pass())["projected"] == 2
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_projection_and_event_marks_rollback_together 结束后继续占用该资源
        await engine.dispose()


async def test_two_consumers_preserve_newer_projection_and_current_eligibility(
    audit_mysql_url: URL,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A later snapshot may finish first; the older consumer must recheck and never overwrite it."""
    # The first consumer pauses with only sequence 1 claimed, allowing the second to take sequence 3.
    claimed, release = asyncio.Event(), asyncio.Event()
    # 为 two_consumers_preserve_newer_projection_and_current_eligibility 准备 first 场景数据
    first: asyncio.Task | None = None

    class ClaimSession(AsyncSession):
        """Pause a completed real primary-key lock exactly once."""

        # 定义异步函数 scalar，接收 self, statement
        async def scalar(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
            # The second consumer uses unchanged SQL and skips the first consumer's held row.
            result = await super().scalar(statement, *args, **kwargs)
            # 依据 first、isinstance、result、Event、asyncio.current_task 区分处理路径，保证 scalar 只执行适用分支
            if asyncio.current_task() is first and isinstance(result, Event) and not claimed.is_set():
                # 调用 claimed.set 完成 scalar 此阶段的边界操作
                claimed.set()
                # 等待 release.wait 完成 scalar 此阶段的边界操作
                await release.wait()
            # 将 result 交还调用方，作为 scalar 的处理结果
            return result

    # 为 two_consumers_preserve_newer_projection_and_current_eligibility 准备 engine 场景数据
    engine = create_async_engine(await create_schema(audit_mysql_url), isolation_level="REPEATABLE READ")
    # 为 two_consumers_preserve_newer_projection_and_current_eligibility 准备 factory 场景数据
    factory = async_sessionmaker(engine, class_=ClaimSession, expire_on_commit=False)
    # 为 two_consumers_preserve_newer_projection_and_current_eligibility 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", factory)
    # 为 two_consumers_preserve_newer_projection_and_current_eligibility 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 two_consumers_preserve_newer_projection_and_current_eligibility 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 two_consumers_preserve_newer_projection_and_current_eligibility 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "AUDIT_OUTBOX_BATCH_SIZE", 2)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 等待 audit.persist 完成 test_two_consumers_preserve_newer_projection_and_current_eligibility 此阶段的边界操作
        await audit.persist(snapshot("a" * 32, 1))
        # 等待 audit.persist 完成 test_two_consumers_preserve_newer_projection_and_current_eligibility 此阶段的边界操作
        await audit.persist(snapshot("a" * 32, 3))
        # 为 two_consumers_preserve_newer_projection_and_current_eligibility 准备 first 场景数据
        first = asyncio.create_task(audit.run_request_audit_pass())
        # 等待 asyncio.wait_for 完成 test_two_consumers_preserve_newer_projection_and_current_eligibility 此阶段的边界操作
        await asyncio.wait_for(claimed.wait(), 5)
        # 保留 second_result 的实际执行结果，供 two_consumers_preserve_newer_projection_and_current_eligibility 核对行为
        second_result = await asyncio.wait_for(audit.run_request_audit_pass(), 5)
        # 调用 release.set 完成 test_two_consumers_preserve_newer_projection_and_current_eligibility 此阶段的边界操作
        release.set()
        # 保留 first_result 的实际执行结果，供 two_consumers_preserve_newer_projection_and_current_eligibility 核对行为
        first_result = await asyncio.wait_for(first, 5)
        # Sequence 3 is already projected when the first consumer current-reads it after the second commit.
        assert first_result["projected"] == second_result["projected"] == 1
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 为 two_consumers_preserve_newer_projection_and_current_eligibility 准备 row 场景数据
            row = await db.get(Entry, "a" * 32)
            # 按查询约定提取 events，让后续逻辑区分空结果和实际记录
            events = (await db.scalars(select(Event))).all()
            # 核对 row、row.sequence、row.status 满足 two_consumers_preserve_newer_projection_and_current_eligibility 的预期契约
            assert row is not None and row.sequence == 3 and row.status == "completed"
            # 核对 row.updated_at.second 满足 two_consumers_preserve_newer_projection_and_current_eligibility 的预期契约
            assert row.updated_at.second == 3
            # 核对 all、len、events、event.projected_at 满足 two_consumers_preserve_newer_projection_and_current_eligibility 的…
            assert len(events) == 2 and all(event.projected_at is not None for event in events)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Reap the paused owner on assertion failures too; never use a server restart as a test's recovery proof.
        release.set()
        # 依据 first 区分处理路径，保证 test_two_consumers_preserve_newer_projection_and_current_eligibility 只执行适用分支
        if first is not None:
            # 等待 asyncio.gather 完成 test_two_consumers_preserve_newer_projection_and_current_eligibility 此阶段的边界操作
            await asyncio.gather(first, return_exceptions=True)
        # 完成 engine.dispose 的资源收尾，避免 test_two_consumers_preserve_newer_projection_and_current_eligibility 结束后继续占用该资源
        await engine.dispose()


# Reference the unchanged single-event MySQL expression independently of the cached implementation.
async def original_projection(db: AsyncSession, value: dict[str, Any]) -> None:

    # 装配 datetime 依赖，使 original_projection 使用标准接口完成其职责
    from datetime import datetime

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import case

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.dialects.mysql import insert

    # Reproduce the pre-change expression so comparisons do not use the candidate's helpers.
    values = dict(value)
    # 逐轮处理 此处限定的输入，使 original_projection 按声明的范围推进
    for key in ("created_at", "updated_at", "finished_at"):
        # 依据 values.get、key 区分处理路径，保证 original_projection 只执行适用分支
        if values.get(key):
            # 为 original_projection 准备 values[key] 场景数据
            values[key] = datetime.fromisoformat(values[key])
    # 为 original_projection 准备 table 场景数据
    table = cast(Table, Entry.__table__)
    # 为 original_projection 准备 statement 场景数据
    statement = insert(table).values(**values)
    # 为 original_projection 准备 newer 场景数据
    newer = statement.inserted.sequence > table.c.sequence
    # 按此处筛选与映射规则准备 updates，限定后续处理的数据范围
    updates = [
        (key, case((newer, statement.inserted[key]), else_=table.c[key]))
        for key in values
        if key not in {"id", "sequence"}
    ]
    # 通过 updates.append 维护 original_projection 的阶段集合，使后续成员处理基于最新状态
    updates.append(("sequence", case((newer, statement.inserted.sequence), else_=table.c.sequence)))
    # 等待 db.execute 完成 original_projection 此阶段的边界操作
    await db.execute(statement.on_duplicate_key_update(updates))


async def test_cached_projection_matches_original_each_event(audit_mysql_url: URL) -> None:
    """Compare every intermediate row, not merely final values that could hide a sparse-update error."""

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy import event

    # 复用真实实现 app.core.database，避免在本模块复制其规则
    from app.core.database import EnterpriseAwareAsyncSession

    # 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
    from app.core.enterprise_context import get_current_enterprise_id, is_current_admin, set_enterprise_context

    # Reuse one real dialect/cache across shapes and tenants while rolling back each reference replay.
    engine = create_async_engine(await create_schema(audit_mysql_url))
    # 为 cached_projection_matches_original_each_event 准备 factory 场景数据
    factory = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 为 cached_projection_matches_original_each_event 准备 table 场景数据
    table = cast(Table, Entry.__table__)
    # 为 cached_projection_matches_original_each_event 准备 first 场景数据
    first = {
        **snapshot("c" * 32),
        "reason": "keep",
        "streaming": True,
        "replayed": False,
        "upstream_response": {"safe": [1, None, "中文"]},
        "mapped_rule_ids": [1, 2],
    }
    # 为 cached_projection_matches_original_each_event 准备 sparse 场景数据
    sparse = {**snapshot("c" * 32, 2), "enterprise_id": 8}
    # 为 cached_projection_matches_original_each_event 准备 cleared 场景数据
    cleared = {
        **snapshot("c" * 32, 3),
        "reason": None,
        "streaming": False,
        "upstream_response": None,
        "mapped_rule_ids": [],
    }
    # 为 cached_projection_matches_original_each_event 准备 different 场景数据
    different = {**first, "id": "d" * 32, "enterprise_id": 8, "reason": "different", "upstream_response": {"safe": [2]}}
    # 为 cached_projection_matches_original_each_event 准备 cases 场景数据
    cases = [
        first,
        sparse,
        {**first, "reason": "stale"},
        {**sparse, "reason": "equal"},
        cleared,
        different,
        dict(reversed(list(different.items()))),
    ]
    # 为 cached_projection_matches_original_each_event 准备 hits 场景数据
    hits: list[str] = []

    # Observe actual engine execution cache status without inspecting payload or replacing the Session path.
    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def observe(conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, many: bool) -> None:
        # 依据 statement.startswith 区分处理路径，保证 observe 只执行适用分支
        if statement.startswith("INSERT INTO request_audit_entries"):
            # 通过 hits.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            hits.append(context.cache_hit.name)

    # 为 cached_projection_matches_original_each_event 准备 prior 场景数据
    prior = get_current_enterprise_id(), is_current_admin()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 observed 的实际执行结果，供 cached_projection_matches_original_each_event 核对行为
        observed = []
        # 逐轮处理 original_projection、project_snapshot，使 test_cached_projection_matches_original_each_event 按声明的范围推进
        for writer in (original_projection, project_snapshot):
            # 为 cached_projection_matches_original_each_event 准备 steps 场景数据
            steps = []
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as db:
                # 逐轮处理 enumerate、cases，使 test_cached_projection_matches_original_each_event 按声明的范围推进
                for index, value in enumerate(cases):
                    # INSERT guards must behave identically with tenant context; no SELECT bypass is claimed.
                    set_enterprise_context(7 if index % 2 else 8)
                    # 等待 writer 完成 test_cached_projection_matches_original_each_event 此阶段的边界操作
                    await writer(db, value)
                    # 通过 steps.append 维护 test_cached_projection_matches_original_each_event 的阶段集合，使后续成员处理基于最新状态
                    steps.append(
                        [dict(row) for row in (await db.execute(select(table).order_by(table.c.id))).mappings()]
                    )
                # 回滚事务，撤销尚未提交的数据库变更
                await db.rollback()
            # 通过 observed.append 维护 test_cached_projection_matches_original_each_event 的阶段集合，使后续成员处理基于最新状态
            observed.append(steps)
        # 核对 observed 满足 cached_projection_matches_original_each_event 的预期契约
        assert observed[0] == observed[1]
        # 核对 observed 满足 cached_projection_matches_original_each_event 的预期契约
        assert observed[1][1][0]["reason"] == "keep"
        # 核对 observed 满足 cached_projection_matches_original_each_event 的预期契约
        assert observed[1][3][0]["reason"] == "keep"
        # 核对 observed 满足 cached_projection_matches_original_each_event 的预期契约
        assert observed[1][4][0]["reason"] is None
        # 核对 observed 满足 cached_projection_matches_original_each_event 的预期契约
        assert observed[1][5][1]["reason"] == "different"
        # 核对 hits、len、cases 满足 cached_projection_matches_original_each_event 的预期契约
        assert "CACHE_HIT" in hits[len(cases) :]
        # The caller rollback must remove every candidate write, with no hidden connection or commit.
        async with factory() as db:
            # 核对 Await.first、db.execute、select、table 满足 cached_projection_matches_original_each_event 的预期契约
            assert (await db.execute(select(table))).first() is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 set_enterprise_context 完成 test_cached_projection_matches_original_each_event 此阶段的边界操作
        set_enterprise_context(*prior)
        # 完成 engine.dispose 的资源收尾，避免 test_cached_projection_matches_original_each_event 结束后继续占用该资源
        await engine.dispose()


async def test_cached_projection_defaults_and_bad_old_event_rollback(audit_mysql_url: URL) -> None:
    """Omitted defaults and invalid obsolete snapshots retain original behavior and transaction ownership."""

    # 装配 datetime 依赖，使 test_cached_projection_defaults_and_bad_old_event_rollback 使用标准接口完成其职责
    from datetime import datetime

    # 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
    from sqlalchemy.exc import IntegrityError

    # Server defaults are sampled only for type/presence; wall-clock timestamps need not be identical across replays.
    engine = create_async_engine(await create_schema(audit_mysql_url))
    # 为 cached_projection_defaults_and_bad_old_event_rollback 准备 factory 场景数据
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 为 cached_projection_defaults_and_bad_old_event_rollback 准备 table 场景数据
    table = cast(Table, Entry.__table__)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 original_projection、project_snapshot，使 test_cached_projection_defaults_and_bad_old_event_rollback 按声明的范围…
        for writer in (original_projection, project_snapshot):
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as db:
                # 等待 writer 完成 test_cached_projection_defaults_and_bad_old_event_rollback 此阶段的边界操作
                await writer(
                    db,
                    {"id": "e" * 32, "sequence": 5, "protocol": "openai_chat", "stage": "start", "status": "started"},
                )
                # 为 cached_projection_defaults_and_bad_old_event_rollback 准备 row 场景数据
                row = (await db.execute(select(table))).mappings().one()
                # 核对 row 满足 cached_projection_defaults_and_bad_old_event_rollback 的预期契约
                assert row["streaming"] is False and row["replayed"] is False
                # 核对 isinstance、datetime、row 满足 cached_projection_defaults_and_bad_old_event_rollback 的预期契约
                assert isinstance(row["created_at"], datetime) and isinstance(row["updated_at"], datetime)
                # 核对 row 满足 cached_projection_defaults_and_bad_old_event_rollback 的预期契约
                assert row["finished_at"] is None and row["reason"] is None
                # Even a stale sequence must parse and reject malformed time before any acknowledgement.
                with pytest.raises(ValueError):
                    # 等待 writer 完成 test_cached_projection_defaults_and_bad_old_event_rollback 此阶段的边界操作
                    await writer(db, {**snapshot("e" * 32, 1), "updated_at": "invalid-time"})
                # 回滚事务，撤销尚未提交的数据库变更
                await db.rollback()
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as db:
                # 等待 writer 完成 test_cached_projection_defaults_and_bad_old_event_rollback 此阶段的边界操作
                await writer(db, snapshot("f" * 32))
                # 核对此路径按约定抛出异常，避免把无错误返回误判为 cached_projection_defaults_and_bad_old_event_rollback 通过
                with pytest.raises(IntegrityError):
                    # 等待 writer 完成 test_cached_projection_defaults_and_bad_old_event_rollback 此阶段的边界操作
                    await writer(db, {**snapshot("g" * 32), "protocol": None})
                # 回滚事务，撤销尚未提交的数据库变更
                await db.rollback()
            # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
            async with factory() as db:
                # 核对 Await.first、db.execute、select、table 满足 cached_projection_defaults_and_bad_old_event_rollback 的预期契约
                assert (await db.execute(select(table))).first() is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_cached_projection_defaults_and_bad_old_event_rollback 结束后继续占用该资源
        await engine.dispose()
