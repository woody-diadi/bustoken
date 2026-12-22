"""Enterprise-scoped content safety policy."""

# 模块说明：实现 content_safety_policy 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 content_safety_policy 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base


# 准备 DEFAULT_MAX_CONTENT_CHARS，作为当前流程的中间状态或输出数据。
DEFAULT_MAX_CONTENT_CHARS = 1_000_000
# 准备 DEFAULT_SYSTEM_PROMPT，作为当前流程的中间状态或输出数据。
DEFAULT_SYSTEM_PROMPT = (
    "你是企业内容安全审核模型。输入已完成配置的前置脱敏，请仅判断剩余风险，不改写或返回正文。"
    '仅返回 JSON，decision 只能为 allow、block、warn 或 log，例如 {"decision":"allow"}。'
)
# 准备 DEFAULT_REVIEW_PROMPT，作为当前流程的中间状态或输出数据。
DEFAULT_REVIEW_PROMPT = """请审核以下{{stage}}阶段内容：

{{message}}

请判断内容是否包含敏感信息、访问凭证、个人隐私、商业秘密或违反企业安全策略的内容。"""


# 业务意图：企业内容安全策略，统一控制输入、输出及本地/云端审核配置。
class ContentSafetyPolicy(Base):
    """企业内容安全策略，统一控制输入、输出及本地/云端审核配置。"""

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "content_safety_policies"
    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (
        UniqueConstraint("enterprise_id", name="uk_content_safety_policy_enterprise"),
        CheckConstraint(
            "(local_account_pool_id IS NULL AND local_collection_id IS NULL) OR "
            "(local_account_pool_id IS NOT NULL AND local_collection_id IS NOT NULL)",
            name="ck_content_safety_policy_local_supply_reference",
        ),
    )

    # 调用 mapped_column 获取 id，供后续业务分支继续处理。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 调用 mapped_column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False, index=True)
    # 调用 mapped_column 获取 enabled，供后续业务分支继续处理。
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 input_validation_enabled，供后续业务分支继续处理。
    input_validation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 调用 mapped_column 获取 output_validation_enabled，供后续业务分支继续处理。
    output_validation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 regex_enabled，供后续业务分支继续处理。
    regex_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 调用 mapped_column 获取 local_llm_enabled，供后续业务分支继续处理。
    local_llm_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 cel_enabled，供后续业务分支继续处理。
    cel_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 cloud_enabled，供后续业务分支继续处理。
    cloud_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 调用 mapped_column 获取 default_action，供后续业务分支继续处理。
    default_action: Mapped[str] = mapped_column(String(16), nullable=False, default="block")
    # 调用 mapped_column 获取 local_account_pool_id，供后续业务分支继续处理。
    local_account_pool_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("account_pools.id"), nullable=True)
    # 调用 mapped_column 获取 local_collection_id，供后续业务分支继续处理。
    local_collection_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_collections.id"), nullable=True
    )
    # 调用 mapped_column 获取 system_prompt，供后续业务分支继续处理。
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False, default=DEFAULT_SYSTEM_PROMPT)
    # 调用 mapped_column 获取 review_prompt，供后续业务分支继续处理。
    review_prompt: Mapped[str] = mapped_column(Text, nullable=False, default=DEFAULT_REVIEW_PROMPT)
    # 调用 mapped_column 获取 llm_temperature，供后续业务分支继续处理。
    llm_temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    # 调用 mapped_column 获取 llm_max_tokens，供后续业务分支继续处理。
    llm_max_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=512)
    # 调用 mapped_column 获取 llm_timeout_ms，供后续业务分支继续处理。
    llm_timeout_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=30000)
    # 调用 mapped_column 获取 llm_failure_mode，供后续业务分支继续处理。
    llm_failure_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="continue")
    # 调用 mapped_column 获取 cloud_combine_strategy，供后续业务分支继续处理。
    cloud_combine_strategy: Mapped[str] = mapped_column(String(16), nullable=False, default="or")
    # 调用 mapped_column 获取 cloud_failure_mode，供后续业务分支继续处理。
    cloud_failure_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="continue")
    # 调用 mapped_column 获取 stream_validation_mode，供后续业务分支继续处理。
    stream_validation_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="strict")
    # 调用 mapped_column 获取 max_content_chars，供后续业务分支继续处理。
    max_content_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=DEFAULT_MAX_CONTENT_CHARS)
    # 调用 mapped_column 获取 active_version，供后续业务分支继续处理。
    active_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 cache_version，供后续业务分支继续处理。
    cache_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 draft_revision，供后续业务分支继续处理。
    draft_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 调用 mapped_column 获取 draft_snapshot，供后续业务分支继续处理。
    draft_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 published_snapshot，供后续业务分支继续处理。
    published_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 version_history，供后续业务分支继续处理。
    version_history: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # 调用 mapped_column 获取 last_publish_key，供后续业务分支继续处理。
    last_publish_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 调用 mapped_column 获取 last_published_at，供后续业务分支继续处理。
    last_published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 调用 mapped_column 获取 last_cache_refresh_at，供后续业务分支继续处理。
    last_cache_refresh_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 调用 mapped_column 获取 cache_refresh_error，供后续业务分支继续处理。
    cache_refresh_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 调用 mapped_column 获取 created_at，供后续业务分支继续处理。
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now())
    # 调用 mapped_column 获取 updated_at，供后续业务分支继续处理。
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime, server_default=func.now(), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
    # 调用 mapped_column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
