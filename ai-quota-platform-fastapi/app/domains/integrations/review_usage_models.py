"""Independent internal review consumption; never a customer billing fact."""

# 模块说明：实现 review_usage_models 的职责、边界和可观察行为。

# 装配 datetime 依赖，使 review_usage_models 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import BigInteger, CheckConstraint, Index, Integer, String, func

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import UtcDateTime, utc_naive_now


# 业务意图：Durable invocation with immutable identity snapshots and nullable usage.
class ContentReviewCall(Base):
    """Durable invocation with immutable identity snapshots and nullable usage."""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "content_review_calls"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        CheckConstraint("status IN ('started','success','error','interrupted')", name="status"),
        CheckConstraint("purpose IN ('runtime','preview','evaluation')", name="purpose"),
        CheckConstraint("usage_quality IN ('known','partial','unknown','invalid')", name="usage_quality"),
        CheckConstraint("input_tokens IS NULL OR input_tokens >= 0", name="input_tokens"),
        CheckConstraint("output_tokens IS NULL OR output_tokens >= 0", name="output_tokens"),
        Index("ix_review_call_enterprise_created", "enterprise_id", "created_at"),
        Index("ix_review_call_enterprise_request", "enterprise_id", "request_id", "stage"),
        Index("ix_review_call_enterprise_context", "enterprise_id", "context_id"),
        Index("ix_review_call_enterprise_model", "enterprise_id", "provider_model_id", "created_at"),
        Index("ix_review_call_enterprise_account", "enterprise_id", "provider_account_id", "created_at"),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # Snapshot IDs intentionally have no cascading FK: account deletion must not erase consumption.
    enterprise_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 调用 mapped_column 获取 purpose，供后续业务分支继续处理。
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 context_id，供后续业务分支继续处理。
    context_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 request_id，供后续业务分支继续处理。
    request_id: Mapped[str | None] = mapped_column(String(64))
    # 调用 mapped_column 获取 stage，供后续业务分支继续处理。
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 policy_source，供后续业务分支继续处理。
    policy_source: Mapped[str] = mapped_column(String(16), nullable=False)
    # 调用 mapped_column 获取 policy_version，供后续业务分支继续处理。
    policy_version: Mapped[int | None] = mapped_column(Integer)
    # 调用 mapped_column 获取 policy_hash，供后续业务分支继续处理。
    policy_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 只保存内容摘要；同一服务端审核上下文不能改内容后重复消费。
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 account_pool_id，供后续业务分支继续处理。
    account_pool_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_account_id，供后续业务分支继续处理。
    provider_account_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 provider_model_id，供后续业务分支继续处理。
    provider_model_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 审核账保留逻辑集合与实际供应商/端点快照，不加入客户治理扣额。
    collection_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 provider_id，供 review_usage_models 后续步骤使用
    provider_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 经 mapped_column 取得 endpoint_identity，供 review_usage_models 后续步骤使用
    endpoint_identity: Mapped[str] = mapped_column(String(64), nullable=False)
    # 调用 mapped_column 获取 binding_id，供后续业务分支继续处理。
    binding_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # 调用 mapped_column 获取 remote_model，供后续业务分支继续处理。
    remote_model: Mapped[str] = mapped_column(
        String(255).with_variant(String(255, collation="utf8mb4_0900_bin"), "mysql"), nullable=False
    )
    # 调用 mapped_column 获取 status，供后续业务分支继续处理。
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="started", server_default="started")
    # 调用 mapped_column 获取 decision，供后续业务分支继续处理。
    decision: Mapped[str | None] = mapped_column(String(16))
    # 调用 mapped_column 获取 error_type，供后续业务分支继续处理。
    error_type: Mapped[str | None] = mapped_column(String(64))
    # 调用 mapped_column 获取 http_status，供后续业务分支继续处理。
    http_status: Mapped[int | None] = mapped_column(Integer)
    # 调用 mapped_column 获取 input_tokens，供后续业务分支继续处理。
    input_tokens: Mapped[int | None] = mapped_column(BigInteger)
    # 调用 mapped_column 获取 output_tokens，供后续业务分支继续处理。
    output_tokens: Mapped[int | None] = mapped_column(BigInteger)
    # 调用 mapped_column 获取 usage_quality，供后续业务分支继续处理。
    usage_quality: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown", server_default="unknown")
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_naive_now, server_default=func.now()
    )
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_naive_now, server_default=func.now(), onupdate=utc_naive_now
    )
    # 调用 mapped_column 获取 finished_at，供后续业务分支继续处理。
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
