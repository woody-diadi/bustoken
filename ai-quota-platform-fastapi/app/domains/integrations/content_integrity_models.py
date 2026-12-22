"""Serialized enterprise content-event chain heads; checkpoint files are independent."""

# 模块说明：实现 content_integrity_models 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 content_integrity_models 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import BigInteger, Integer, String, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import UtcDateTime, utc_naive_now


# 业务意图：One locked head per enterprise; legacy history is not retroactively authenticated.
class ContentEventChainHead(Base):
    """One locked head per enterprise; legacy history is not retroactively authenticated."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "content_event_chain_heads"
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 调用 mapped_column 获取 chain_id，供后续业务分支继续处理。
    chain_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    # 调用 mapped_column 获取 baseline_event_id，供后续业务分支继续处理。
    baseline_event_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 genesis_hash，供后续业务分支继续处理。
    genesis_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 last_sequence，供后续业务分支继续处理。
    last_sequence: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 last_hash，供后续业务分支继续处理。
    last_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 checkpoint_sequence，供后续业务分支继续处理。
    checkpoint_sequence: Mapped[int | None] = mapped_column(BigInteger)
    # 调用 mapped_column 获取 checkpoint_at，供后续业务分支继续处理。
    checkpoint_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_naive_now, server_default=func.now()
    )
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_naive_now, server_default=func.now(), onupdate=utc_naive_now
    )
