"""Durable producer receipts, bounded admission, cancellation and lifespan ownership."""

# 装配 asyncio 依赖，使 test_request_audit_writer 使用标准接口完成其职责
import asyncio

# 装配 ContextVar 依赖，使 test_request_audit_writer 使用标准接口完成其职责
from contextvars import ContextVar

# 装配 json 依赖，使 test_request_audit_writer 使用标准接口完成其职责
import json

# 装配 Path 依赖，使 test_request_audit_writer 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 test_request_audit_writer 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_request_audit_writer 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Event

# 复用真实实现 app.domains.integrations.request_audit_writer，避免在本模块复制其规则
from app.domains.integrations.request_audit_writer import AuditWriter

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import audit_db as audit_db

# 复用真实实现 test.unit.test_request_audit，避免在本模块复制其规则
from test.unit.test_request_audit import rows


def snapshot(identity: int) -> dict[str, Any]:
    """Use only harmless metadata with nested mutable data to test snapshot ownership."""
    # 将 identity 交还调用方，作为 snapshot 的处理结果
    return {"id": f"{identity:032d}", "sequence": 1, "enterprise_id": identity, "mapped_rule_ids": [1]}


async def test_one_commit_acknowledges_concurrent_events_only_after_durability(audit_db, monkeypatch) -> None:
    """Concurrent producers wait for a real transaction, then all events are independently readable."""
    # 为 one_commit_acknowledges_concurrent_events_only_after_durability 准备 (started, release) 场景数据
    started, release = asyncio.Event(), asyncio.Event()
    # 为 one_commit_acknowledges_concurrent_events_only_after_durability 准备 commits 场景数据
    commits = 0

    class BarrierSession(AsyncSession):
        """Pause before a real COMMIT, rather than replacing database persistence with a mock."""

        # 定义异步函数 commit，接收 self
        async def commit(self) -> None:
            # 复用并允许修改外层函数的状态 commits
            nonlocal commits
            # 推进 commits 的累计状态，让后续判定包含本轮处理结果
            commits += 1
            # 调用 started.set 完成 commit 此阶段的边界操作
            started.set()
            # 等待 release.wait 完成 commit 此阶段的边界操作
            await release.wait()
            # 调用 super(…).commit 执行其约定操作
            await super().commit()

    # 为 one_commit_acknowledges_concurrent_events_only_after_durability 准备 factory 场景数据
    factory = async_sessionmaker(audit_db.kw["bind"], class_=BarrierSession, expire_on_commit=False)
    # 为 one_commit_acknowledges_concurrent_events_only_after_durability 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 把资源使用限定在 audit.audit_delivery() 内，退出时交还上下文管理器收尾
    async with audit.audit_delivery():
        # 按此处筛选与映射规则准备 producers，限定后续处理的数据范围
        producers = [asyncio.create_task(audit.persist(snapshot(index))) for index in range(16)]
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.wait_for 完成 test_one_commit_acknowledges_concurrent_events_only_after_durability 此阶段的边界操作
            await asyncio.wait_for(started.wait(), 2)
            # 核对 any、producer.done、producers 满足 one_commit_acknowledges_concurrent_events_only_after_durability 的预期契约
            assert not any(producer.done() for producer in producers)
            # 核对 rows、audit_db、Event 满足 one_commit_acknowledges_concurrent_events_only_after_durability 的预期契约
            assert await rows(audit_db, Event) == []
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 release.set 完成 test_one_commit_acknowledges_concurrent_events_only_after_durability 此阶段的边界操作
            release.set()
            # 等待 asyncio.gather 完成 test_one_commit_acknowledges_concurrent_events_only_after_durability 此阶段的边界操作
            await asyncio.gather(*producers)
    # 核对 commits 满足 one_commit_acknowledges_concurrent_events_only_after_durability 的预期契约
    assert commits == 1
    # 核对 row.enterprise_id、set、range、rows、audit_db 满足 one_commit_acknowledges_concurrent_events_only_after_durability 的…
    assert {row.enterprise_id for row in await rows(audit_db, Event)} == set(range(16))


async def test_batch_conflict_rolls_back_and_checks_each_stable_identity(audit_db) -> None:
    """Identical redelivery succeeds, conflicting redelivery fails, and a fresh peer still commits."""
    # 为 batch_conflict_rolls_back_and_checks_each_stable_identity 准备 existing 场景数据
    existing = snapshot(1)
    # 等待 audit.persist 完成 test_batch_conflict_rolls_back_and_checks_each_stable_identity 此阶段的边界操作
    await audit.persist(existing)
    # 把资源使用限定在 audit.audit_delivery() 内，退出时交还上下文管理器收尾
    async with audit.audit_delivery():
        # 为 batch_conflict_rolls_back_and_checks_each_stable_identity 准备 outcomes 场景数据
        outcomes = await asyncio.gather(
            audit.persist(existing),
            audit.persist({**existing, "enterprise_id": 999}),
            audit.persist(snapshot(2)),
            return_exceptions=True,
        )
    # 核对 outcomes 满足 batch_conflict_rolls_back_and_checks_each_stable_identity 的预期契约
    assert outcomes[0] is None and outcomes[2] is None
    # 核对 isinstance、IntegrityError、outcomes 满足 batch_conflict_rolls_back_and_checks_each_stable_identity 的预期契约
    assert isinstance(outcomes[1], IntegrityError)
    # 按此处筛选与映射规则准备 stored，限定后续处理的数据范围
    stored = {row.entry_id: row.snapshot for row in await rows(audit_db, Event)}
    # 核对 stored、existing、snapshot 满足 batch_conflict_rolls_back_and_checks_each_stable_identity 的预期契约
    assert stored == {existing["id"]: existing, snapshot(2)["id"]: snapshot(2)}


@pytest.mark.parametrize("bound", ["count", "bytes"])
async def test_bounds_include_inflight_and_reuse_capacity_after_commit(bound: str) -> None:
    """A blocked database cannot accumulate unbounded snapshots or consume caller mutations."""
    # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 (started, release) 场景数据
    started, release = asyncio.Event(), asyncio.Event()
    # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 committed 场景数据
    committed: list[dict[str, Any]] = []
    # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 tenant 场景数据
    tenant: ContextVar[int | None] = ContextVar("test_tenant", default=None)

    # 定义异步函数 commit，接收 values
    async def commit(values: list[dict[str, Any]]) -> None:
        # Cross-tenant writes must never inherit the first producer's context or mutable payload.
        assert tenant.get() is None
        # 调用 started.set 完成 commit 此阶段的边界操作
        started.set()
        # 等待 release.wait 完成 commit 此阶段的边界操作
        await release.wait()
        # 通过 committed.extend 维护 commit 的阶段集合，使后续成员处理基于最新状态
        committed.extend(values)

    # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 value 场景数据
    value = snapshot(1)
    # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 size 场景数据
    size = len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 writer 场景数据
    writer = AuditWriter(
        commit, max_pending=1 if bound == "count" else 64, max_bytes=size if bound == "bytes" else 1024
    )
    # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 token 场景数据
    token = tenant.set(7)
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 receipt 场景数据
        receipt = writer.submit(value)
        # 核对 receipt 满足 bounds_include_inflight_and_reuse_capacity_after_commit 的预期契约
        assert receipt is not None
        # 通过 value[索引].append 维护 test_bounds_include_inflight_and_reuse_capacity_after_commit 的阶段集合，使后续成员处理基于最新状态
        value["mapped_rule_ids"].append(99)
        # 等待 asyncio.wait_for 完成 test_bounds_include_inflight_and_reuse_capacity_after_commit 此阶段的边界操作
        await asyncio.wait_for(started.wait(), 2)
        # 核对 writer.submit、snapshot 满足 bounds_include_inflight_and_reuse_capacity_after_commit 的预期契约
        assert writer.submit(snapshot(2)) is None
        # 调用 release.set 完成 test_bounds_include_inflight_and_reuse_capacity_after_commit 此阶段的边界操作
        release.set()
        # 求值 await receipt
        await receipt
        # 为 bounds_include_inflight_and_reuse_capacity_after_commit 准备 second 场景数据
        second = writer.submit(snapshot(2))
        # 核对 second 满足 bounds_include_inflight_and_reuse_capacity_after_commit 的预期契约
        assert second is not None
        # 求值 await second
        await second
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 release.set 完成 test_bounds_include_inflight_and_reuse_capacity_after_commit 此阶段的边界操作
        release.set()
        # 完成 writer.close 的资源收尾，避免 test_bounds_include_inflight_and_reuse_capacity_after_commit 结束后继续占用该资源
        await writer.close()
        # 调用 tenant.reset 完成 test_bounds_include_inflight_and_reuse_capacity_after_commit 此阶段的边界操作
        tenant.reset(token)
    # 核对 committed、snapshot 满足 bounds_include_inflight_and_reuse_capacity_after_commit 的预期契约
    assert committed == [snapshot(1), snapshot(2)]
    # 核对 writer.submit、snapshot 满足 bounds_include_inflight_and_reuse_capacity_after_commit 的预期契约
    assert writer.submit(snapshot(3)) is None


async def test_cancelled_producer_does_not_cancel_peer_commit(audit_db, monkeypatch) -> None:
    """Cancellation after INSERT leaves the durable peer delivery and the writer usable."""
    # 为 cancelled_producer_does_not_cancel_peer_commit 准备 (started, release) 场景数据
    started, release = asyncio.Event(), asyncio.Event()
    # 为 cancelled_producer_does_not_cancel_peer_commit 准备 original 场景数据
    original = audit._persist_batch

    # 定义异步函数 blocked_commit，接收 values
    async def blocked_commit(values: list[dict[str, Any]]) -> None:
        # 调用 started.set 完成 blocked_commit 此阶段的边界操作
        started.set()
        # 等待 release.wait 完成 blocked_commit 此阶段的边界操作
        await release.wait()
        # 等待 original 完成 blocked_commit 此阶段的边界操作
        await original(values)

    # 为 cancelled_producer_does_not_cancel_peer_commit 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "_persist_batch", blocked_commit)
    # 把资源使用限定在 audit.audit_delivery() 内，退出时交还上下文管理器收尾
    async with audit.audit_delivery():
        # 为 cancelled_producer_does_not_cancel_peer_commit 准备 first 场景数据
        first = asyncio.create_task(audit.persist(snapshot(1)))
        # 为 cancelled_producer_does_not_cancel_peer_commit 准备 second 场景数据
        second = asyncio.create_task(audit.persist(snapshot(2)))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 asyncio.wait_for 完成 test_cancelled_producer_does_not_cancel_peer_commit 此阶段的边界操作
            await asyncio.wait_for(started.wait(), 2)
            # 调用 first.cancel 完成 test_cancelled_producer_does_not_cancel_peer_commit 此阶段的边界操作
            first.cancel()
            # 核对此路径按约定抛出异常，避免把无错误返回误判为 cancelled_producer_does_not_cancel_peer_commit 通过
            with pytest.raises(asyncio.CancelledError):
                # 求值 await first
                await first
            # 核对 second.done 满足 cancelled_producer_does_not_cancel_peer_commit 的预期契约
            assert not second.done()
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 release.set 完成 test_cancelled_producer_does_not_cancel_peer_commit 此阶段的边界操作
            release.set()
            # 求值 await second
            await second
    # 核对 row.entry_id、snapshot、rows、audit_db、Event 满足 cancelled_producer_does_not_cancel_peer_commit 的预期契约
    assert {row.entry_id for row in await rows(audit_db, Event)} == {snapshot(1)["id"], snapshot(2)["id"]}


@pytest.mark.parametrize("failure", ["timeout", "commit"])
async def test_failed_batch_spools_every_event_and_can_be_replayed(
    audit_db, monkeypatch, tmp_path: Path, failure: str
) -> None:
    """No caller receives an early success when a real INSERT is rolled back before COMMIT."""

    class FailingSession(AsyncSession):
        """Fail after real INSERT to prove rollback, timeout and the existing fsync fallback."""

        # 定义异步函数 commit，接收 self
        async def commit(self) -> None:
            # 依据 failure 区分处理路径，保证 commit 只执行适用分支
            if failure == "timeout":
                # 等待 asyncio.Event(…).wait 完成 commit 此阶段的边界操作
                await asyncio.Event().wait()
            # 终止 commit 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("injected commit failure")

    # 为 failed_batch_spools_every_event_and_can_be_replayed 准备 factory 场景数据
    factory = async_sessionmaker(audit_db.kw["bind"], class_=FailingSession, expire_on_commit=False)
    # 为 failed_batch_spools_every_event_and_can_be_replayed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 failed_batch_spools_every_event_and_can_be_replayed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_DB_TIMEOUT_SECONDS", 0.1)

    # 定义异步函数 emit，接收 identity
    async def emit(identity: int) -> None:
        # Independent request contexts must each retain their own fallback event on a batch failure.
        token = audit.current.set(audit.AuditContext(snapshot(identity)))
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 等待 audit.emit 完成 emit 此阶段的边界操作
            await audit.emit(status="completed")
            # 核对 audit.current.get(…).recording_failed、audit.current.get 满足 emit 的预期契约
            assert not audit.current.get().recording_failed
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 调用 audit.current.reset 完成 emit 此阶段的边界操作
            audit.current.reset(token)

    # 把资源使用限定在 audit.audit_delivery() 内，退出时交还上下文管理器收尾
    async with audit.audit_delivery():
        # 等待 asyncio.gather 完成 test_failed_batch_spools_every_event_and_can_be_replayed 此阶段的边界操作
        await asyncio.gather(*(emit(index) for index in range(4)))
    # 核对 rows、audit_db、Event 满足 failed_batch_spools_every_event_and_can_be_replayed 的预期契约
    assert await rows(audit_db, Event) == []
    # 为 failed_batch_spools_every_event_and_can_be_replayed 准备 files 场景数据
    files = list((tmp_path / "spool").glob("*.json"))
    # 核对 len、files 满足 failed_batch_spools_every_event_and_can_be_replayed 的预期契约
    assert len(files) == 4
    # 为 failed_batch_spools_every_event_and_can_be_replayed 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", audit_db)
    # Replay twice checks the immutable-ID contract even when an acknowledgement was lost.
    for path in files:
        # 恢复 values 的结构化输入，后续逻辑只处理解析后的数据形状
        values = json.loads(path.read_text(encoding="utf-8"))
        # 等待 audit.persist 完成 test_failed_batch_spools_every_event_and_can_be_replayed 此阶段的边界操作
        await audit.persist(values)
        # 等待 audit.persist 完成 test_failed_batch_spools_every_event_and_can_be_replayed 此阶段的边界操作
        await audit.persist(values)
    # 核对 len、rows、audit_db、Event 满足 failed_batch_spools_every_event_and_can_be_replayed 的预期契约
    assert len(await rows(audit_db, Event)) == 4


async def test_shutdown_waits_for_accepted_delivery_even_if_cancelled() -> None:
    """Application cancellation cannot dispose pools while an accepted commit still uses them."""
    # 为 shutdown_waits_for_accepted_delivery_even_if_cancelled 准备 (started, release) 场景数据
    started, release = asyncio.Event(), asyncio.Event()

    # 定义异步函数 commit，接收 _values
    async def commit(_values: list[dict[str, Any]]) -> None:
        # 调用 started.set 完成 commit 此阶段的边界操作
        started.set()
        # 等待 release.wait 完成 commit 此阶段的边界操作
        await release.wait()

    # 为 shutdown_waits_for_accepted_delivery_even_if_cancelled 准备 writer 场景数据
    writer = AuditWriter(commit)
    # 为 shutdown_waits_for_accepted_delivery_even_if_cancelled 准备 receipt 场景数据
    receipt = writer.submit(snapshot(1))
    # 核对 receipt 满足 shutdown_waits_for_accepted_delivery_even_if_cancelled 的预期契约
    assert receipt is not None
    # 等待 asyncio.wait_for 完成 test_shutdown_waits_for_accepted_delivery_even_if_cancelled 此阶段的边界操作
    await asyncio.wait_for(started.wait(), 2)
    # 为 shutdown_waits_for_accepted_delivery_even_if_cancelled 准备 closing 场景数据
    closing = asyncio.create_task(writer.close())
    # 等待 asyncio.sleep 完成 test_shutdown_waits_for_accepted_delivery_even_if_cancelled 此阶段的边界操作
    await asyncio.sleep(0)
    # 调用 closing.cancel 完成 test_shutdown_waits_for_accepted_delivery_even_if_cancelled 此阶段的边界操作
    closing.cancel()
    # 等待 asyncio.sleep 完成 test_shutdown_waits_for_accepted_delivery_even_if_cancelled 此阶段的边界操作
    await asyncio.sleep(0)
    # 核对 closing.done、receipt.done 满足 shutdown_waits_for_accepted_delivery_even_if_cancelled 的预期契约
    assert not closing.done() and not receipt.done()
    # 核对 writer.submit、snapshot 满足 shutdown_waits_for_accepted_delivery_even_if_cancelled 的预期契约
    assert writer.submit(snapshot(2)) is None
    # 调用 release.set 完成 test_shutdown_waits_for_accepted_delivery_even_if_cancelled 此阶段的边界操作
    release.set()
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 shutdown_waits_for_accepted_delivery_even_if_cancelled 通过
    with pytest.raises(asyncio.CancelledError):
        # 求值 await closing
        await closing
    # 求值 await receipt
    await receipt


async def test_overflow_uses_direct_persistence_and_batches_are_bounded(audit_db, monkeypatch) -> None:
    """Saturation never drops an event, including batches beyond the configured statement limit."""
    # 为 overflow_uses_direct_persistence_and_batches_are_bounded 准备 engine 场景数据
    engine = audit_db.kw["bind"]
    # 为 overflow_uses_direct_persistence_and_batches_are_bounded 准备 sizes 场景数据
    sizes: list[int] = []

    # 定义函数 observe，接收 _conn, _cursor, statement, parameters, _context, execu…
    def observe(_conn, _cursor, statement, parameters, _context, executemany) -> None:
        # Count only immutable event INSERTs; direct overflow stays a single event transaction.
        if statement.startswith("INSERT INTO request_audit_events"):
            # 通过 sizes.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            sizes.append(len(parameters) if executemany else 1)

    # 调用 event.listen 完成 test_overflow_uses_direct_persistence_and_batches_are_bounded 此阶段的边界操作
    event.listen(engine.sync_engine, "before_cursor_execute", observe)
    # 为 overflow_uses_direct_persistence_and_batches_are_bounded 准备 original 场景数据
    original = audit.AuditWriter
    # 为 overflow_uses_direct_persistence_and_batches_are_bounded 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "AuditWriter", lambda commit: original(commit, batch_size=2, max_pending=4))
    # 把资源使用限定在 audit.audit_delivery(), audit.audit_delivery() 内，退出时交还上下文管理器收尾
    async with audit.audit_delivery(), audit.audit_delivery():
        # 等待 asyncio.gather 完成 test_overflow_uses_direct_persistence_and_batches_are_bounded 此阶段的边界操作
        await asyncio.gather(*(audit.persist(snapshot(index)) for index in range(9)))
    # 核对 sorted、sizes 满足 overflow_uses_direct_persistence_and_batches_are_bounded 的预期契约
    assert sorted(sizes) == [1, 1, 1, 1, 1, 2, 2]
    # 核对 len、rows、audit_db、Event 满足 overflow_uses_direct_persistence_and_batches_are_bounded 的预期契约
    assert len(await rows(audit_db, Event)) == 9
    # 核对 audit._writers、asyncio.get_running_loop 满足 overflow_uses_direct_persistence_and_batches_are_bounded 的预期契约
    assert asyncio.get_running_loop() not in audit._writers
