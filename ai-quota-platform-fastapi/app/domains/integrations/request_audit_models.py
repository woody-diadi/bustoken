"""Safe request arrival facts and their asynchronous search projection."""

# 模块说明：实现 request_audit_models 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 request_audit_models 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, BigInteger, Boolean, Index, Integer, String, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import UtcDateTime, utc_naive_now


# 业务意图：Idempotent durable delivery, independent of gateway/billing transactions.
class RequestAuditEvent(Base):
    """Idempotent durable delivery, independent of gateway/billing transactions."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "request_audit_events"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        Index("ix_request_audit_pending", "projected_at", "created_at"),
        # InnoDB appends the complete primary key, covering the fair retry scan.
        Index("ix_request_audit_pending_updated", "projected_at", "updated_at", "created_at"),
    )
    # 调用 mapped_column 获取 entry_id，供后续业务分支继续处理。
    entry_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # 调用 mapped_column 获取 sequence，供后续业务分支继续处理。
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int | None] = mapped_column(Integer)
    # 调用 mapped_column 获取 snapshot，供后续业务分支继续处理。
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    # 调用 mapped_column 获取 projected_at，供后续业务分支继续处理。
    projected_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_naive_now, server_default=func.now()
    )
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_naive_now, server_default=func.now(), onupdate=utc_naive_now
    )


# 业务意图：One HTTP arrival, including arrivals that never produce a GatewayRequest.
class RequestAuditEntry(Base):
    """One HTTP arrival, including arrivals that never produce a GatewayRequest."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "request_audit_entries"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        Index("ix_request_audit_enterprise_created", "enterprise_id", "created_at"),
        Index("ix_request_audit_enterprise_request", "enterprise_id", "request_id"),
        Index("ix_request_audit_status_created", "status", "created_at"),
    )
    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # 调用 mapped_column 获取 sequence，供后续业务分支继续处理。
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    # Historical identity snapshots intentionally have no cascading business FKs.
    enterprise_id: Mapped[int | None] = mapped_column(Integer)
    # 调用 mapped_column 获取 user_id，供后续业务分支继续处理。
    user_id: Mapped[int | None] = mapped_column(Integer)
    # 调用 mapped_column 获取 access_key_id，供后续业务分支继续处理。
    access_key_id: Mapped[int | None] = mapped_column(BigInteger)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str | None] = mapped_column(String(64))
    # 仅错误内容形成映射前后对照；正常正文与历史缺失正文均留空，不从上游证据回填。
    trace_id: Mapped[str | None] = mapped_column(String(64), comment="与客户端响应一致的追踪 ID")
    # 经 mapped_column 取得 response_provider_id，供 request_audit_models 后续步骤使用
    response_provider_id: Mapped[int | None] = mapped_column(Integer, comment="最终响应实际供应商 ID")
    # 经 mapped_column 取得 upstream_response，供 request_audit_models 后续步骤使用
    upstream_response: Mapped[dict | None] = mapped_column(JSON, comment="已补 trace_id 的映射前错误正文或错误帧")
    # 经 mapped_column 取得 client_response，供 request_audit_models 后续步骤使用
    client_response: Mapped[dict | None] = mapped_column(JSON, comment="实际发送给客户端的错误正文或错误帧")
    # 经 mapped_column 取得 mapped_rule_ids，供 request_audit_models 后续步骤使用
    mapped_rule_ids: Mapped[list | None] = mapped_column(JSON, comment="本次响应命中的错误映射规则 ID")
    # 调用 mapped_column 获取 validation_request_id，供后续业务分支继续处理。
    validation_request_id: Mapped[str | None] = mapped_column(String(64))
    # 调用 mapped_column 获取 protocol，供后续业务分支继续处理。
    protocol: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 request_model，供后续业务分支继续处理。
    request_model: Mapped[str | None] = mapped_column(String(128))
    # 调用 mapped_column 获取 streaming，供后续业务分支继续处理。
    streaming: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 replayed，供后续业务分支继续处理。
    replayed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # 调用 mapped_column 获取 stage，供后续业务分支继续处理。
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 gateway_status，供后续业务分支继续处理。
    gateway_status: Mapped[str | None] = mapped_column(String(32))
    # 调用 mapped_column 获取 http_status，供后续业务分支继续处理。
    http_status: Mapped[int | None] = mapped_column(Integer)
    # 调用 mapped_column 获取 reason，供后续业务分支继续处理。
    reason: Mapped[str | None] = mapped_column(String(64))
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, server_default=func.now(), onupdate=utc_naive_now
    )
    # 调用 mapped_column 获取 finished_at，供后续业务分支继续处理。
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
