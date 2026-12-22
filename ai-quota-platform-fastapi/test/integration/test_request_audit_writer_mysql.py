"""Real InnoDB producer group commits with production tenant guards and audit projection."""

# 装配 asyncio 依赖，使 test_request_audit_writer_mysql 使用标准接口完成其职责
import asyncio

# 装配 nullcontext 依赖，使 test_request_audit_writer_mysql 使用标准接口完成其职责
from contextlib import nullcontext

# 装配 os 依赖，使 test_request_audit_writer_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_request_audit_writer_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 time 依赖，使 test_request_audit_writer_mysql 使用标准接口完成其职责
import time

# 装配 Any 依赖，使 test_request_audit_writer_mysql 使用标准接口完成其职责
from typing import Any

# 装配 pytest 依赖，使 test_request_audit_writer_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import event, select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.exc import IntegrityError

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import EnterpriseAwareAsyncSession

# 复用真实实现 app.core.enterprise_context，避免在本模块复制其规则
from app.core.enterprise_context import get_current_enterprise_id, set_enterprise_context

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry as Entry

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEvent as Event

# 复用真实实现 test.integration.test_request_audit_claim_mysql，避免在本模块复制其规则
from test.integration.test_request_audit_claim_mysql import audit_mysql_url as audit_mysql_url

# 复用真实实现 test.integration.test_request_audit_claim_mysql，避免在本模块复制其规则
from test.integration.test_request_audit_claim_mysql import create_schema, snapshot


# The endpoint fixture owns its process/datadir; never use the configured application database.
pytestmark = pytest.mark.skipif(os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires owned MySQL")


async def test_group_commit_reduces_transactions_without_changing_events(
    audit_mysql_url: URL, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, record_property
) -> None:
    """Exercise equal concurrent workloads; compare transaction count and every persisted snapshot."""
    # 为 group_commit_reduces_transactions_without_changing_events 准备 engine 场景数据
    engine = create_async_engine(
        await create_schema(audit_mysql_url), isolation_level="REPEATABLE READ", pool_size=8, max_overflow=0
    )
    # 为 group_commit_reduces_transactions_without_changing_events 准备 factory 场景数据
    factory = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 为 group_commit_reduces_transactions_without_changing_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 group_commit_reduces_transactions_without_changing_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "async_session", factory)
    # 为 group_commit_reduces_transactions_without_changing_events 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 为 group_commit_reduces_transactions_without_changing_events 准备 commits 场景数据
    commits = 0
    # 为 group_commit_reduces_transactions_without_changing_events 准备 observations 场景数据
    observations: dict[str, Any] = {}

    # 定义函数 on_commit，接收 _connection
    def on_commit(_connection) -> None:
        # 复用并允许修改外层函数的状态 commits
        nonlocal commits
        # 推进 commits 的累计状态，让后续判定包含本轮处理结果
        commits += 1

    # 调用 event.listen 完成 test_group_commit_reduces_transactions_without_changing_events 此阶段的边界操作
    event.listen(engine.sync_engine, "commit", on_commit)

    # 定义异步函数 producer，接收 identity, tenant
    async def producer(identity: str, tenant: int) -> None:
        # Same-tenant sequence ordering is maintained by awaiting each durable receipt.
        set_enterprise_context(tenant)
        # 逐轮处理 range，使 producer 按声明的范围推进
        for sequence in range(1, 5):
            # 等待 audit.persist 完成 producer 此阶段的边界操作
            await audit.persist({**snapshot(identity, sequence), "enterprise_id": tenant})

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 逐轮处理 此处限定的输入，使 test_group_commit_reduces_transactions_without_changing_events 按声明的范围推进
        for grouped in (False, True):
            # 为 group_commit_reduces_transactions_without_changing_events 准备 commits 场景数据
            commits = 0
            # 为 started 捕获单调计时基准，避免系统时钟校正影响耗时或超时判断
            started = time.perf_counter()
            # 把资源使用限定在 audit.audit_delivery() if grouped else nullcontex… 内，退出时交还上下文管理器收尾
            async with audit.audit_delivery() if grouped else nullcontext():
                # 等待 asyncio.gather 完成 test_group_commit_reduces_transactions_without_changing_events 此阶段的边界操作
                await asyncio.gather(*(producer(f"{int(grouped)}{index:031d}", 7 + index % 2) for index in range(32)))
            # 为 group_commit_reduces_transactions_without_changing_events 准备 observations['grouped' if grouped else 'di…
            observations["grouped" if grouped else "direct"] = {
                "commits": commits,
                "seconds": time.perf_counter() - started,
            }
        # 核对 observations 满足 group_commit_reduces_transactions_without_changing_events 的预期契约
        assert observations["direct"]["commits"] == 128
        # 核对 observations 满足 group_commit_reduces_transactions_without_changing_events 的预期契约
        assert observations["grouped"]["commits"] <= 16
        # Read from a new neutral session; each acknowledged identity and all intermediate states must exist.
        async with factory() as db:
            # 为 group_commit_reduces_transactions_without_changing_events 准备 stored 场景数据
            stored = list((await db.scalars(select(Event))).all())
        # 核对 len、stored 满足 group_commit_reduces_transactions_without_changing_events 的预期契约
        assert len(stored) == 256
        # 逐轮处理 stored，使 test_group_commit_reduces_transactions_without_changing_events 按声明的范围推进
        for row in stored:
            # 核对 row.snapshot、row.enterprise_id、snapshot、row.entry_id、row.sequence 满足 group_commit_reduces_transactions…
            assert row.snapshot == {**snapshot(row.entry_id, row.sequence), "enterprise_id": row.enterprise_id}
            # 核对 row.enterprise_id、int、row.entry_id 满足 group_commit_reduces_transactions_without_changing_events 的预期契约
            assert row.enterprise_id == 7 + int(row.entry_id[1:]) % 2
        # The unchanged consumer must project every final sequence and acknowledge every immutable event.
        # The pass returns a non-empty statistics mapping even after it drains; bound every test loop.
        for _ in range(5):
            # 为 group_commit_reduces_transactions_without_changing_events 准备 counts 场景数据
            counts = await audit.run_request_audit_pass()
            # 依据 counts 区分处理路径，保证 test_group_commit_reduces_transactions_without_changing_events 只执行适用分支
            if not counts["projected"]:
                # 结束当前循环，继续执行循环后的步骤
                break
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else:
            # 核对 group_commit_reduces_transactions_without_changing_events 的调用或失败契约，防止仅返回成功而漏验副作用
            pytest.fail("audit projection did not drain within five bounded passes")
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 为 group_commit_reduces_transactions_without_changing_events 准备 entries 场景数据
            entries = list((await db.scalars(select(Entry))).all())
            # 为 group_commit_reduces_transactions_without_changing_events 准备 pending 场景数据
            pending = list((await db.scalars(select(Event).where(Event.projected_at.is_(None)))).all())
        # 核对 all、len、entries、row.sequence 满足 group_commit_reduces_transactions_without_changing_events 的预期契约
        assert len(entries) == 64 and all(row.sequence == 4 for row in entries)
        # 核对 pending 满足 group_commit_reduces_transactions_without_changing_events 的预期契约
        assert pending == []
        # 调用 record_property 完成 test_group_commit_reduces_transactions_without_changing_events 此阶段的边界操作
        record_property("audit_group_commit", observations)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_group_commit_reduces_transactions_without_changing_events 结束后继续占用该资源
        await engine.dispose()


@pytest.mark.parametrize("conflict", [False, True])
async def test_cross_tenant_duplicate_batch_preserves_strict_redelivery(
    audit_mysql_url: URL, monkeypatch: pytest.MonkeyPatch, conflict: bool
) -> None:
    """A duplicate makes InnoDB roll back the batch; independent verification cannot inherit tenant 7."""
    # 为 cross_tenant_duplicate_batch_preserves_strict_redelivery 准备 engine 场景数据
    engine = create_async_engine(await create_schema(audit_mysql_url), isolation_level="REPEATABLE READ")
    # 为 cross_tenant_duplicate_batch_preserves_strict_redelivery 准备 factory 场景数据
    factory = async_sessionmaker(engine, class_=EnterpriseAwareAsyncSession, expire_on_commit=False)
    # 为 cross_tenant_duplicate_batch_preserves_strict_redelivery 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 为 cross_tenant_duplicate_batch_preserves_strict_redelivery 准备 initial 场景数据
    initial = {**snapshot("a" * 32), "enterprise_id": 7}
    # 等待 audit.persist 完成 test_cross_tenant_duplicate_batch_preserves_strict_redelivery 此阶段的边界操作
    await audit.persist(initial)
    # 为 cross_tenant_duplicate_batch_preserves_strict_redelivery 准备 original 场景数据
    original = audit._persist_batch

    # 定义异步函数 assert_neutral，接收 values
    async def assert_neutral(values: list[dict[str, Any]]) -> None:
        # 核对 get_current_enterprise_id 满足 assert_neutral 的预期契约
        assert get_current_enterprise_id() is None
        # 等待 original 完成 assert_neutral 此阶段的边界操作
        await original(values)

    # 为 cross_tenant_duplicate_batch_preserves_strict_redelivery 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(audit, "_persist_batch", assert_neutral)

    # 定义异步函数 producer，接收 values
    async def producer(values: dict[str, Any]) -> None:
        # 调用 set_enterprise_context 完成 producer 此阶段的边界操作
        set_enterprise_context(values["enterprise_id"])
        # 等待 audit.persist 完成 producer 此阶段的边界操作
        await audit.persist(values)

    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 把资源使用限定在 audit.audit_delivery() 内，退出时交还上下文管理器收尾
        async with audit.audit_delivery():
            # 保留 results 的实际执行结果，供 cross_tenant_duplicate_batch_preserves_strict_redelivery 核对行为
            results = await asyncio.gather(
                producer({**initial, "status": "different"} if conflict else initial),
                producer({**snapshot("b" * 32), "enterprise_id": 8}),
                return_exceptions=True,
            )
        # 核对 conflict、isinstance、IntegrityError、results 满足 cross_tenant_duplicate_batch_preserves_strict_redelivery 的预期…
        assert isinstance(results[0], IntegrityError) if conflict else results[0] is None
        # 核对 results 满足 cross_tenant_duplicate_batch_preserves_strict_redelivery 的预期契约
        assert results[1] is None
        # 把资源使用限定在 factory() 内，退出时交还上下文管理器收尾
        async with factory() as db:
            # 按此处筛选与映射规则准备 stored，限定后续处理的数据范围
            stored = {row.entry_id: row.snapshot for row in (await db.scalars(select(Event))).all()}
        # 核对 stored、initial、snapshot 满足 cross_tenant_duplicate_batch_preserves_strict_redelivery 的预期契约
        assert stored == {initial["id"]: initial, "b" * 32: {**snapshot("b" * 32), "enterprise_id": 8}}
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 engine.dispose 的资源收尾，避免 test_cross_tenant_duplicate_batch_preserves_strict_redelivery 结束后继续占用该资源
        await engine.dispose()
