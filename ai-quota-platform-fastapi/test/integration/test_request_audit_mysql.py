"""BUG-12 upgrade and actual asynchronous projection on a disposable MySQL instance."""

# 模块说明：实现 test_request_audit_mysql 的职责、边界和可观察行为。

# Resolve historical scripts from the repository archive, independently of the working directory.
import os

# 装配 Path 依赖，使 test_request_audit_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_request_audit_mysql 使用标准接口完成其职责
import pytest

# 数据库操作只使用隔离夹具连接，异步投影也连接同一临时实例。
from sqlalchemy import select, text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Connection

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.domains.integrations，避免在本模块复制其规则
from app.domains.integrations import request_audit as audit

# 复用真实实现 app.domains.integrations.request_audit_models，避免在本模块复制其规则
from app.domains.integrations.request_audit_models import RequestAuditEntry

# 复用真实实现 test.integration.test_content_review_usage_mysql，避免在本模块复制其规则
from test.integration.test_content_review_usage_mysql import execute_script

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import isolated_mysql as isolated_mysql




# 调用 skipif 获取 pytestmark，供后续业务分支继续处理。
pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_ISOLATED_MYSQL") != "1", reason="Requires explicitly enabled isolated MySQL"
)
# 准备 ROOT，作为当前流程的中间状态或输出数据。
ROOT = Path(__file__).resolve().parents[2]


# Current-schema projection preserves existing rows and rejects stale deliveries.
async def test_current_schema_and_atomic_projection(
    isolated_mysql: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Preserve existing rows and monotonic projection on the current initialization schema."""
    # 准备 db，作为当前流程的中间状态或输出数据。
    db = isolated_mysql
    # 调用 decode 获取 previous，供后续业务分支继续处理。
    full = (ROOT / "docs/sql/full/initial_schema.sql").read_text(encoding="utf-8")
    execute_script(db, full.replace("tokenplatform", "request_audit_current"))
    # Setup commits on its own connection before async projection sessions begin.
    with db.engine.begin() as setup:
        setup.execute(
            text(
                "INSERT INTO request_audit_current.request_audit_entries (id, sequence, protocol, stage, status) "
                "VALUES (:id, 1, 'openai_chat', 'finished', 'completed')"
            ),
            {"id": "historical"},
        )
        existing = setup.execute(
            text(
                "SELECT sequence, status, trace_id, response_provider_id, upstream_response, client_response, mapped_rule_ids "
                "FROM request_audit_current.request_audit_entries WHERE id=:id"
            ),
            {"id": "historical"},
        ).one()
        assert tuple(existing) == (1, "completed", None, None, None, None, None)
    # 调用 read_text 获取 full，供后续业务分支继续处理。
    url = db.engine.url.set(drivername="mysql+aiomysql", database="request_audit_current")
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine(url)
    # 调用 async_sessionmaker 获取 factory，供后续业务分支继续处理。
    factory = async_sessionmaker(engine, expire_on_commit=False)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit, "async_session", factory)
    # 升级回归的审计写入与投影均绑定同一隔离实例。
    monkeypatch.setattr(audit, "request_audit_session", factory)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit.settings, "REQUEST_AUDIT_SPOOL_DIRECTORY", str(tmp_path / "spool"))
    # 准备 snapshot，作为当前流程的中间状态或输出数据。
    snapshot = {
        "id": "a" * 32,
        "sequence": 2,
        "enterprise_id": 7,
        "protocol": "openai_chat",
        "stage": "body",
        "status": "rejected",
        "created_at": "2026-09-10T00:00:00",
        "updated_at": "2026-09-10T00:00:01",
        "finished_at": "2026-09-10T00:00:01",
    }
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 调用 persist 完成当前阶段的外部交互或状态处理。
        await audit.persist(snapshot)
        # 调用 persist 完成当前阶段的外部交互或状态处理。
        await audit.persist(snapshot)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert (await audit.run_request_audit_pass())["projected"] == 1
        # 调用 persist 完成当前阶段的外部交互或状态处理。
        await audit.persist({**snapshot, "sequence": 1, "status": "started"})
        # 调用 run_request_audit_pass 完成当前阶段的外部交互或状态处理。
        await audit.run_request_audit_pass()
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with factory() as session:
            # 历史行与新投影各一条，重复及较早事件不得增加记录或回退最终状态。
            row, historical = (await session.scalars(select(RequestAuditEntry).order_by(RequestAuditEntry.id))).all()
            # 核对 row.id、row.status、row.sequence、snapshot 满足 upgrade_and_atomic_projection 的预期契约
            assert row.id == snapshot["id"] and row.status == "rejected" and row.sequence == 2
            # 核对 historical.id、historical.status、historical.sequence 满足 upgrade_and_atomic_projection 的预期契约
            assert historical.id == "historical" and historical.status == "completed" and historical.sequence == 1
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
