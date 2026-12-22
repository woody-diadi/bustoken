"""Canonical SQLAlchemy registry shared by every application domain."""

# 模块说明：实现 base 的职责、边界和可观察行为。

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import MetaData

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import DeclarativeBase


# 准备 NAMING_CONVENTION，作为当前流程的中间状态或输出数据。
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


# 业务意图：Single declarative base for platform and business domain models.
class Base(DeclarativeBase):
    """Single declarative base for platform and business domain models."""

    # 调用 MetaData 获取 metadata，供后续业务分支继续处理。
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
