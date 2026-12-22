"""Ordered MySQL batching preserves sparse/NULL updates, delivery facts and atomic rollback."""

# Use a disposable release schema on the configured test server without changing that server's resource budget.
from collections.abc import Iterator

# 装配 Path 依赖，使 test_request_audit_batch_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 Any 依赖，使 test_request_audit_batch_mysql 使用标准接口完成其职责
from typing import Any

# 装配 uuid4 依赖，使 test_request_audit_batch_mysql 使用标准接口完成其职责
from uuid import uuid4

# 装配 pytest 依赖，使 test_request_audit_batch_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry as Entry

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Event

# 复用真实实现 app.domains.integrations.request_audit_projection，避免在本模块复制其规则
from app.domains.integrations.request_audit_projection import project_snapshot, project_snapshots

# 复用真实实现 test.integration.test_be08_mysql_redis_acceptance，避免在本模块复制其规则
from test.integration.test_be08_mysql_redis_acceptance import _engine

# 复用真实实现 test.support.mysql_schema，避免在本模块复制其规则
from test.support.mysql_schema import temporary_release_schema


@pytest.fixture(scope="module")
def audit_schema() -> Iterator[str]:
    """Only a generated and verified-absent schema is eligible for installation or cleanup."""
    # 把资源使用限定在 temporary_release_schema() 内，退出时交还上下文管理器收尾
    with temporary_release_schema() as schema:
        # 向调用方逐项交付 schema
        yield schema


def snapshot(identity: str, sequence: int, **changes: Any) -> dict[str, Any]:
    """Provide required fields and fixed timestamps for exact reference comparison."""
    # No secrets or real user content are included in these durable audit facts.
    return {
        "id": identity,
        "sequence": sequence,
        "protocol": "openai_chat",
        "stage": "finished",
        "status": "completed",
        "enterprise_id": 7,
        "created_at": "2026-10-01T00:00:00",
        "updated_at": "2026-10-01T00:00:01",
        **changes,
    }


async def test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays(audit_schema: str) -> None:
    """Compare real stored columns at multiple boundaries, including equal and obsolete sequences."""
    # 为 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 准备 engine 场景数据
    engine = _engine(audit_schema)
    # 为 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 准备 identity 场景数据
    identity = uuid4().hex
    # 为 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 准备 groups 场景数据
    groups = [
        [snapshot(identity, 1, reason="keep", upstream_response={"safe": [None, "中文"]})],
        [snapshot(identity, 2), snapshot(identity, 1), snapshot(identity, 2)],
        [snapshot(identity, 3, reason=None), snapshot(identity, 4, reason="next"), snapshot(identity, 5, reason=None)],
        [snapshot(uuid4().hex, 1, enterprise_id=8) for _ in range(105)],
    ]
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 保留 observed 的实际执行结果，供 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 核对行为
        observed = []
        # 逐轮处理 此处限定的输入，使 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 按声明的范围推进
        for batched in (False, True):
            # 为 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 准备 steps 场景数据
            steps = []
            # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
            async with sessions() as db:
                # 逐轮处理 groups，使 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 按声明的范围推进
                for group in groups:
                    # Reference and candidate execute the same original order and roll back after each replay.
                    if batched:
                        # 等待 project_snapshots 完成 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays…
                        await project_snapshots(db, group)
                    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                    else:
                        # 逐轮处理 group，使 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 按声明的范围推进
                        for value in group:
                            # 等待 project_snapshot 完成 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_repl…
                            await project_snapshot(db, value)
                    # 通过 steps.append 维护 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 的阶段集合，使后…
                    steps.append(
                        [dict(row) for row in (await db.execute(select(Entry.__table__).order_by(Entry.id))).mappings()]
                    )
                # 回滚事务，撤销尚未提交的数据库变更
                await db.rollback()
            # 通过 observed.append 维护 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 的阶段集合，使后续成员处理…
            observed.append(steps)
        # 核对 observed 满足 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 的预期契约
        assert observed[0] == observed[1]
        # 核对 observed 满足 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 的预期契约
        assert observed[1][1][0]["reason"] == "keep"
        # 核对 observed 满足 ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 的预期契约
        assert observed[1][2][0]["reason"] is None
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_ordered_batches_equal_single_writes_for_shapes_nulls_and_replays 结束后继续占用该资源
        await engine.dispose()


async def test_batch_ack_is_atomic_and_uses_one_set_update(
    audit_schema: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """One hundred same-shape events need one projection execution and one acknowledgement execution."""
    # 为 batch_ack_is_atomic_and_uses_one_set_update 准备 engine 场景数据
    engine = _engine(audit_schema)
    # 为 batch_ack_is_atomic_and_uses_one_set_update 准备 sessions 场景数据
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # 为 batch_ack_is_atomic_and_uses_one_set_update 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", sessions)
    # 为 batch_ack_is_atomic_and_uses_one_set_update 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", sessions)
    # 为 batch_ack_is_atomic_and_uses_one_set_update 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 batch_ack_is_atomic_and_uses_one_set_update 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "AUDIT_OUTBOX_BATCH_SIZE", 100)
    # 按此处筛选与映射规则准备 identities，限定后续处理的数据范围
    identities = [uuid4().hex for _ in range(100)]
    # 为 batch_ack_is_atomic_and_uses_one_set_update 准备 writes 场景数据
    writes: list[tuple[str, bool]] = []

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def observe(conn: Any, cursor: Any, sql: str, parameters: Any, context: Any, many: bool) -> None:
        """Count DBAPI executions without capturing parameters or changing transaction behavior."""
        # 依据 sql.startswith 区分处理路径，保证 observe 只执行适用分支
        if sql.startswith("INSERT INTO request_audit_entries") or sql.startswith("UPDATE request_audit_events"):
            # 通过 writes.append 维护 observe 的阶段集合，使后续成员处理基于最新状态
            writes.append((sql.split()[0], many))

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 identities，使 test_batch_ack_is_atomic_and_uses_one_set_update 按声明的范围推进
        for identity in identities:
            # 等待 audit.persist 完成 test_batch_ack_is_atomic_and_uses_one_set_update 此阶段的边界操作
            await audit.persist(snapshot(identity, 1))
        # 为 batch_ack_is_atomic_and_uses_one_set_update 准备 original 场景数据
        original = audit.project_snapshots

        async def fail_after_write(db: AsyncSession, values: list[dict[str, Any]]) -> None:
            """Inject an error after successful real projection SQL, before acknowledgements."""
            # 等待 original 完成 fail_after_write 此阶段的边界操作
            await original(db, values)
            # 终止 fail_after_write 此条失败路径，将异常交给调用方决定后续处理
            raise RuntimeError("after batch")

        # 为 batch_ack_is_atomic_and_uses_one_set_update 替换此处依赖，使测试输入和外部副作用可控
        monkeypatch.setattr(audit, "project_snapshots", fail_after_write)
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 batch_ack_is_atomic_and_uses_one_set_update 通过
        with pytest.raises(RuntimeError, match="after batch"):
            # 等待 audit.run_request_audit_pass 完成 test_batch_ack_is_atomic_and_uses_one_set_update 此阶段的边界操作
            await audit.run_request_audit_pass()
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 Await.all、db.scalars、select、Entry 满足 batch_ack_is_atomic_and_uses_one_set_update 的预期契约
            assert not (await db.scalars(select(Entry))).all()
            # 按查询约定提取 events，让后续逻辑区分空结果和实际记录
            events = (await db.scalars(select(Event))).all()
            # 核对 all、len、events、value.projected_at 满足 batch_ack_is_atomic_and_uses_one_set_update 的预期契约
            assert len(events) == 100 and all(value.projected_at is None for value in events)
        # Retry consumes the exact durable events, with no partial or falsely acknowledged first attempt.
        monkeypatch.setattr(audit, "project_snapshots", original)
        # 通过 writes.clear 维护 test_batch_ack_is_atomic_and_uses_one_set_update 的阶段集合，使后续成员处理基于最新状态
        writes.clear()
        # 核对 audit.run_request_audit_pass 满足 batch_ack_is_atomic_and_uses_one_set_update 的预期契约
        assert await audit.run_request_audit_pass() == {"recovered": 0, "projected": 100}
        # 核对 writes 满足 batch_ack_is_atomic_and_uses_one_set_update 的预期契约
        assert writes == [("INSERT", True), ("UPDATE", False)]
        # 将数据库操作限定在 sessions() 的生命周期内，由上下文完成退出处理
        async with sessions() as db:
            # 核对 len、Await.all、db.scalars、select、Entry 满足 batch_ack_is_atomic_and_uses_one_set_update 的预期契约
            assert len((await db.scalars(select(Entry))).all()) == 100
            # 核对 all、value.projected_at、Await.all、db.scalars、select 满足 batch_ack_is_atomic_and_uses_one_set_update 的预期契约
            assert all(value.projected_at is not None for value in (await db.scalars(select(Event))).all())
        # 核对 audit.run_request_audit_pass 满足 batch_ack_is_atomic_and_uses_one_set_update 的预期契约
        assert await audit.run_request_audit_pass() == {"recovered": 0, "projected": 0}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_batch_ack_is_atomic_and_uses_one_set_update 结束后继续占用该资源
        await engine.dispose()
