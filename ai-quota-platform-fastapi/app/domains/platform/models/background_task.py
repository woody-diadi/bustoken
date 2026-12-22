"""Durable job leases and progress shared by all Poller processes."""

# 模块说明：实现 background_task 的职责、边界和可观察行为。

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 datetime 依赖，使 background_task 使用标准接口完成其职责
from datetime import datetime

# 装配 Any 依赖，使 background_task 使用标准接口完成其职责
from typing import Any

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, CheckConstraint, Index, String

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, UtcDateTime


# 业务意图：One fixed Poller key per job; JSON holds its schedule cursor and latest diagnostics.
class BackgroundTaskRun(TimestampMixin, Base):
    """One fixed Poller key per job; JSON holds its schedule cursor and latest diagnostics."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "background_task_runs"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        CheckConstraint("status IN ('pending','running','succeeded')", name="background_task_status"),
        CheckConstraint(
            "(status = 'running' AND claim_token IS NOT NULL AND claim_expires_at IS NOT NULL) OR "
            "(status <> 'running' AND claim_token IS NULL AND claim_expires_at IS NULL)",
            name="background_task_claim",
        ),
        Index("ix_background_task_runs_cleanup", "status", "updated_at"),
        {"comment": "后台任务执行凭据", "info": {"domain": "platform", "reliability": "durable_task_receipt"}},
    )

    # 调用 mapped_column 获取 idempotency_key，供后续业务分支继续处理。
    idempotency_key: Mapped[str] = mapped_column(String(256), primary_key=True)
    # 调用 mapped_column 获取 task_name，供后续业务分支继续处理。
    task_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="任务名称")
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 claim_token，供后续业务分支继续处理。
    claim_token: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="任务领取令牌")
    # 调用 mapped_column 获取 claim_expires_at，供后续业务分支继续处理。
    claim_expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 调用 mapped_column 获取 result，供后续业务分支继续处理。
    result: Mapped[int | dict[str, Any] | None] = mapped_column(JSON, nullable=True, comment="成功执行结果")


# 准备 __all__，作为当前流程的中间状态或输出数据。
__all__ = ["BackgroundTaskRun"]
