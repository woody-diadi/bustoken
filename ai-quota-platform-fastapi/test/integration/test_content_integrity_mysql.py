"""Current-schema MySQL concurrent append and independent checkpoint verification."""

# 模块说明：实现 test_content_integrity_mysql 的职责、边界和可观察行为。

# 装配 asyncio 依赖，使 test_content_integrity_mysql 使用标准接口完成其职责
import asyncio

# 装配 os 依赖，使 test_content_integrity_mysql 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_content_integrity_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_content_integrity_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity as integrity

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import content_integrity_verification as verification

# 复用真实实现 app.domains.integrations.content_integrity_models，避免在本模块复制其规则
from app.domains.integrations.content_integrity_models import ContentEventChainHead as Head

# 复用真实实现 app.domains.integrations.models，避免在本模块复制其规则
from app.domains.integrations.models import ContentValidationEvent as Event

# 复用真实实现 test.integration.test_content_review_usage_mysql，避免在本模块复制其规则
from test.integration.test_content_review_usage_mysql import execute_script

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import isolated_mysql as isolated_mysql

# 复用真实实现 test.unit.test_content_integrity，避免在本模块复制其规则
from test.unit.test_content_integrity import anchors

# 复用真实实现 test.unit.test_content_safety_event_privacy，避免在本模块复制其规则
from test.unit.test_content_safety_event_privacy import private_event


# 调用 skipif 获取 pytestmark，供后续业务分支继续处理。
pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires explicitly enabled isolated MySQL"
)
# 准备 ROOT，作为当前流程的中间状态或输出数据。
ROOT = Path(__file__).resolve().parents[2]


# 业务意图：Prove current-schema locking, rollback and checkpoint integrity with independent sessions.
async def test_current_schema_concurrency_and_checkpoint(isolated_mysql, monkeypatch, tmp_path):
    """Prove current-schema locking, rollback and checkpoint integrity with independent sessions."""
    # 准备 db，作为当前流程的中间状态或输出数据。
    db = isolated_mysql
    # 调用 decode 获取 old，供后续业务分支继续处理。
    full = (ROOT / "docs/sql/full/initial_schema.sql").read_text(encoding="utf-8")
    execute_script(db, full.replace("tokenplatform", "content_integrity_current"))
    engine = create_async_engine(db.engine.url.set(drivername="mysql+aiomysql", database="content_integrity_current"), pool_size=12)
    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(verification, "async_session", factory)
    # 调用 anchors 完成当前阶段的外部交互或状态处理。
    anchors(monkeypatch, tmp_path)

    # 业务意图：Concurrent workers allocate physical IDs and chain sequences inside one transaction.
    async def append(number, *, rollback=False):
        """Concurrent workers allocate physical IDs and chain sequences inside one transaction."""
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with factory() as session:
            # 调用 private_event 获取 event，供后续业务分支继续处理。
            event = private_event(number, 7, "input", "block")
            # 准备 event.id，作为当前流程的中间状态或输出数据。
            event.id = None
            # 准备 event.provider_response_json，作为当前流程的中间状态或输出数据。
            event.provider_response_json = {"浮点证据": [1.0, 0.5, None, True]}
            # 调用 append_event 完成当前阶段的外部交互或状态处理。
            await integrity.append_event(session, event)
            # 根据 rollback 选择对应业务分支。
            if rollback:
                # 调用 rollback 完成当前阶段的外部交互或状态处理。
                await session.rollback()
            # 处理前置分支未命中后的兜底路径，并完成必要收尾。
            else:
                # 调用 commit 完成当前阶段的外部交互或状态处理。
                await session.commit()

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 gather 完成当前阶段的外部交互或状态处理。
        await asyncio.gather(*(append(number) for number in range(1, 21)))
        # 调用 append 完成当前阶段的外部交互或状态处理。
        await append(21, rollback=True)
        # 调用 append 完成当前阶段的外部交互或状态处理。
        await append(22)
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with factory() as session:
            # 调用 all 获取 events，供后续业务分支继续处理。
            events = (await session.scalars(select(Event).order_by(Event.chain_sequence))).all()
            # 保证内部不变量成立，避免无效状态继续传播。
            assert [event.chain_sequence for event in events] == list(range(1, 22))
            # 保证内部不变量成立，避免无效状态继续传播。
            assert all(integrity.record_status(event)["status"] == "record_valid" for event in events)
            # 调用 get 获取 head，供后续业务分支继续处理。
            head = await session.get(Head, 7)
            # 保证内部不变量成立，避免无效状态继续传播。
            assert head.last_sequence == 21
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await verification.run_content_integrity_pass())["verified"] == 1
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with factory() as session:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert (await verification.verify_chain(session, 7))["status"] == "verified"
        # A database administrator recomputing the entire chain cannot match an existing external checkpoint.
        async with factory() as session:
            # 调用 get 获取 head，供后续业务分支继续处理。
            head = await session.get(Head, 7)
            # 准备 previous，作为当前流程的中间状态或输出数据。
            previous = head.genesis_hash
            # 遍历 (await session.scalars(select(Event).order_by(Event.chain_sequence))).a…，逐项执行当前集合的处理逻辑。
            for event in (await session.scalars(select(Event).order_by(Event.chain_sequence))).all():
                # 准备 event.action，作为当前流程的中间状态或输出数据。
                event.action = "allow"
                # 准备 event.previous_event_hash，作为当前流程的中间状态或输出数据。
                event.previous_event_hash = previous
                # 调用 event_digest 获取 event.event_hash，供后续业务分支继续处理。
                event.event_hash = integrity.event_digest(event)
                # 准备 previous，作为当前流程的中间状态或输出数据。
                previous = event.event_hash
            # 准备 head.last_hash，作为当前流程的中间状态或输出数据。
            head.last_hash = previous
            # 调用 commit 完成当前阶段的外部交互或状态处理。
            await session.commit()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with factory() as session:
            # 保证内部不变量成立，避免无效状态继续传播。
            assert (await verification.verify_chain(session, 7))["status"] == "failed"
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
