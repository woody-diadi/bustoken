"""Enterprise calendar fixture for isolated SQLite integration-style unit tests."""

# Reuse the actual enterprise schema and inserts, avoiding mocks of calendar authorization.
from sqlalchemy import Column, MetaData, Table

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncConnection

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise


async def add_calendar_enterprise(connection: AsyncConnection, timezone: str = "UTC") -> None:
    """Create the calendar owner used by the surrounding isolated test tables."""
    # Only the caller-owned in-memory database is touched; no configured database is consulted.
    # Copy mapped columns without MySQL-specific CHECK functions unsupported by SQLite.
    table = Table(
        "enterprises",
        MetaData(),
        *[Column(column.name, column.type, primary_key=column.primary_key) for column in Enterprise.__table__.c],
    )
    # 等待 connection.run_sync 完成 add_calendar_enterprise 此阶段的边界操作
    await connection.run_sync(lambda sync: table.create(sync, checkfirst=True))
    # 等待 connection.execute 完成 add_calendar_enterprise 此阶段的边界操作
    await connection.execute(
        table.insert().values(id=7, name="Calendar fixture", code="calendar", financial_timezone=timezone)
    )
