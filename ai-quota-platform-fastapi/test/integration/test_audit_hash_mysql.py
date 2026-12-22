"""BUG-25：在临时 MySQL 上验证真实写入、微秒落库和温/冷归档哈希。"""

# 模块说明：实现 test_audit_hash_mysql 的职责、边界和可观察行为。

# 装配 AsyncIterator 依赖，使 test_audit_hash_mysql 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 timedelta 依赖，使 test_audit_hash_mysql 使用标准接口完成其职责
from datetime import timedelta

# 装配 Path 依赖，使 test_audit_hash_mysql 使用标准接口完成其职责
from pathlib import Path

# 装配 pytest 依赖，使 test_audit_hash_mysql 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import text

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import Connection

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains，避免在本模块复制其规则
from app.domains import load_domain_models

# 复用真实实现 app.domains.archival，避免在本模块复制其规则
from app.domains.archival import runtime as archival_runtime

# 复用真实实现 app.domains.archival.models，避免在本模块复制其规则
from app.domains.archival.models import ArchiveManifest

# 复用真实实现 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用真实实现 app.domains.platform.models.audit_log，避免在本模块复制其规则
from app.domains.platform.models.audit_log import AuditLog

# 复用真实实现 app.domains.platform.models.audit_log_archive，避免在本模块复制其规则
from app.domains.platform.models.audit_log_archive import AuditLogArchive

# 复用真实实现 app.domains.platform.models.audit_task，避免在本模块复制其规则
from app.domains.platform.models.audit_task import AuditChainHead

# 复用真实实现 app.domains.platform.services，避免在本模块复制其规则
from app.domains.platform.services import audit_service

# 复用真实实现 app.utils.hash_utils，避免在本模块复制其规则
from app.utils.hash_utils import AUDIT_HASH_CANONICALIZATION_VERSION

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import isolated_mysql as isolated_mysql

# 复用真实实现 test.integration.test_content_safety_rule_mysql，避免在本模块复制其规则
from test.integration.test_content_safety_rule_mysql import pytestmark as pytestmark

# 复用真实实现 test.unit.test_audit_hash_integrity，避免在本模块复制其规则
from test.unit.test_audit_hash_integrity import NEW_FIELDS, RECORDED_AT, assert_stored_integrity, write_audit


# 业务意图：复用已确认归测试所有的独立实例，以真实模型建立专用库和最小外键父表。
@pytest.fixture
async def audit_mysql(isolated_mysql: Connection) -> AsyncIterator[AsyncSession]:
    """复用已确认归测试所有的独立实例，以真实模型建立专用库和最小外键父表。"""
    # 调用 load_domain_models 完成当前阶段的外部交互或状态处理。
    load_domain_models()
    # 调用 execute 完成当前阶段的外部交互或状态处理。
    isolated_mysql.execute(text("CREATE DATABASE bug25 CHARACTER SET utf8mb4"))
    # 调用 set 获取 url，供后续业务分支继续处理。
    url = isolated_mysql.engine.url.set(drivername="mysql+aiomysql", database="bug25")
    # 调用 create_async_engine 获取 engine，供后续业务分支继续处理。
    engine = create_async_engine(url)
    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with engine.begin() as connection:
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await connection.execute(text("CREATE TABLE users (id INT PRIMARY KEY)"))
            # 调用 execute 完成当前阶段的外部交互或状态处理。
            await connection.execute(text("CREATE TABLE enterprises (id INT PRIMARY KEY)"))
            # 调用 run_sync 完成当前阶段的外部交互或状态处理。
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync,
                    tables=[
                        ArchiveManifest.__table__,
                        AuditLog.__table__,
                        AuditLogArchive.__table__,
                        AuditChainHead.__table__,
                    ],
                )
            )
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # 执行当前表达式，保持其副作用和初始化时序。
            yield session
    # 处理前置分支未命中后的兜底路径，并完成必要收尾。
    finally:
        # 调用 dispose 完成当前阶段的外部交互或状态处理。
        await engine.dispose()
        # 调用 execute 完成当前阶段的外部交互或状态处理。
        isolated_mysql.execute(text("DROP DATABASE bug25"))


# 业务意图：未改记录在 MySQL 和冷热迁移后不误报；新增字段和版本被改动时必须失败。
async def test_mysql_writer_verification_and_archive_round_trip(
    audit_mysql: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """未改记录在 MySQL 和冷热迁移后不误报；新增字段和版本被改动时必须失败。"""
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(audit_service, "_now", lambda: RECORDED_AT)
    # 调用 setattr 完成当前阶段的外部交互或状态处理。
    monkeypatch.setattr(settings, "ARCHIVE_COLD_ROOT", str(tmp_path / "cold"))
    # 调用 write_audit 获取 log_id，供后续业务分支继续处理。
    log_id = await write_audit(audit_mysql)
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_mysql, valid=True, tier="hot", log_id=log_id)
    # 调用 get 获取 row，供后续业务分支继续处理。
    row = await audit_mysql.get(AuditLog, log_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row is not None and row.created_at == RECORDED_AT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert row.canonicalization_version == AUDIT_HASH_CANONICALIZATION_VERSION
    # 准备 original_hash，作为当前流程的中间状态或输出数据。
    original_hash = row.log_hash
    # 遍历 [*NEW_FIELDS, ('canonicalization_version', 'audit-hash-v99')]，逐项执行当前集合的处理逻辑。
    for field, changed in [*NEW_FIELDS, ("canonicalization_version", "audit-hash-v99")]:
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await audit_mysql.get(AuditLog, log_id)
        # 调用 getattr 获取 original，供后续业务分支继续处理。
        original = getattr(row, field)
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        setattr(row, field, changed)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await audit_mysql.commit()
        # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
        await assert_stored_integrity(audit_mysql, valid=False, tier="hot", log_id=log_id)
        # 调用 get 获取 row，供后续业务分支继续处理。
        row = await audit_mysql.get(AuditLog, log_id)
        # 保证内部不变量成立，避免无效状态继续传播。
        assert row.log_hash == original_hash
        # 调用 setattr 完成当前阶段的外部交互或状态处理。
        setattr(row, field, original)
        # 调用 commit 完成当前阶段的外部交互或状态处理。
        await audit_mysql.commit()
    # 准备 arguments，作为当前流程的中间状态或输出数据。
    arguments = {
        "enterprise_id": None,
        "cutoff": RECORDED_AT + timedelta(days=1),
        "batch_size": 10,
        "now": RECORDED_AT + timedelta(days=90),
    }
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await archival_runtime._warm_audit_logs(audit_mysql, **arguments) == 1
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await audit_mysql.commit()
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_mysql, valid=True, tier="warm", log_id=log_id)
    # 调用 get 获取 archived，供后续业务分支继续处理。
    archived = await audit_mysql.get(AuditLogArchive, log_id)
    # 保证内部不变量成立，避免无效状态继续传播。
    assert archived is not None and archived.created_at == RECORDED_AT
    # 保证内部不变量成立，避免无效状态继续传播。
    assert archived.log_hash == original_hash
    # 保证内部不变量成立，避免无效状态继续传播。
    assert await archival_runtime._cool_audit_logs(audit_mysql, configured_path="bug25", **arguments) == 1
    # 调用 commit 完成当前阶段的外部交互或状态处理。
    await audit_mysql.commit()
    # 调用 assert_stored_integrity 完成当前阶段的外部交互或状态处理。
    await assert_stored_integrity(audit_mysql, valid=True, tier="cold", log_id=log_id)
