"""Enterprise account health settings persisted in enterprises.config.account_health.

Suggested values are only for the first edit. The gateway never uses them as
fallback configuration: an unconfigured enterprise keeps its original checks.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 logging 依赖，使 account_health_policy 使用标准接口完成其职责
import logging

# 装配 Any, Self 依赖，使 account_health_policy 使用标准接口完成其职责
from typing import Any, Self

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise


# 经 logging.getLogger 取得 logger，供 account_health_policy 后续步骤使用
logger = logging.getLogger(__name__)
# 保存 CONFIG_KEY 的阶段状态，供 account_health_policy 后续判断与输出复用
CONFIG_KEY = "account_health"


# 定义 HealthSettings，集中描述该类型的数据与行为
class HealthSettings(BaseModel):
    # 经 ConfigDict 取得 model_config，供 account_health_policy 后续步骤使用
    model_config = ConfigDict(extra="forbid", frozen=True)

    # 固定 enabled 的字段类型边界，供构造与后续校验保持一致
    enabled: StrictBool
    # 经 Field 取得 failure_threshold，供 account_health_policy 后续步骤使用
    failure_threshold: StrictInt = Field(ge=1, le=100)
    # 经 Field 取得 failure_window_seconds，供 account_health_policy 后续步骤使用
    failure_window_seconds: StrictInt = Field(ge=1, le=86400)
    # 经 Field 取得 cooldown_seconds，供 account_health_policy 后续步骤使用
    cooldown_seconds: StrictInt = Field(ge=1, le=86400)
    # 经 Field 取得 rate_limit_seconds，供 account_health_policy 后续步骤使用
    rate_limit_seconds: StrictInt = Field(ge=1, le=86400)
    # 经 Field 取得 auth_cooldown_seconds，供 account_health_policy 后续步骤使用
    auth_cooldown_seconds: StrictInt = Field(ge=1, le=86400)
    # 经 Field 取得 max_cooldown_seconds，供 account_health_policy 后续步骤使用
    max_cooldown_seconds: StrictInt = Field(ge=1, le=604800)
    # 经 Field 取得 probe_lease_seconds，供 account_health_policy 后续步骤使用
    probe_lease_seconds: StrictInt = Field(ge=1, le=3600)
    # 经 Field 取得 redis_timeout_ms，供 account_health_policy 后续步骤使用
    redis_timeout_ms: StrictInt = Field(ge=10, le=5000)
    # 经 Field 取得 state_retention_seconds，供 account_health_policy 后续步骤使用
    state_retention_seconds: StrictInt = Field(ge=1, le=2592000)

    # 定义函数 coherent_durations，接收 self
    @model_validator(mode="after")
    def coherent_durations(self) -> Self:
        # 用 self.max_cooldown_seconds、max、self.cooldown_seconds、self.rate_li… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if max(self.cooldown_seconds, self.rate_limit_seconds, self.auth_cooldown_seconds) > self.max_cooldown_seconds:
            # 终止 coherent_durations 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("cooldown durations must not exceed max_cooldown_seconds")
        # 用 self.state_retention_seconds、max、self.max_cooldown_seconds、self.… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.state_retention_seconds < max(
            self.max_cooldown_seconds, self.failure_window_seconds, self.probe_lease_seconds
        ):
            # 终止 coherent_durations 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("state_retention_seconds must cover the cooldown, failure window and probe lease")
        # 用 self.redis_timeout_ms、self.probe_lease_seconds 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.redis_timeout_ms >= self.probe_lease_seconds * 1000 / 3:
            # 终止 coherent_durations 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("redis_timeout_ms must be shorter than one third of the probe lease")
        # 将 self 交还调用方，作为 coherent_durations 的处理结果
        return self


# 定义 HealthPolicy，集中描述该类型的数据与行为
class HealthPolicy(HealthSettings):
    # 经 Field 取得 version，供 account_health_policy 后续步骤使用
    version: StrictInt = Field(ge=1)


# 定义 HealthPolicyWrite，集中描述该类型的数据与行为
class HealthPolicyWrite(BaseModel):
    # 经 ConfigDict 取得 model_config，供 account_health_policy 后续步骤使用
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 expected_version，供 account_health_policy 后续步骤使用
    expected_version: StrictInt = Field(ge=0)
    # 固定 settings 的字段类型边界，供构造与后续校验保持一致
    settings: HealthSettings


def initial_settings() -> HealthSettings:
    """Initial form values only; after saving the database is authoritative."""
    # 将 HealthSettings 交还调用方，作为 initial_settings 的处理结果
    return HealthSettings(
        enabled=True,
        failure_threshold=3,
        failure_window_seconds=120,
        cooldown_seconds=30,
        rate_limit_seconds=60,
        auth_cooldown_seconds=300,
        max_cooldown_seconds=86400,
        probe_lease_seconds=120,
        redis_timeout_ms=200,
        state_retention_seconds=86400,
    )


# 定义函数 policy_from_config，接收 config
def policy_from_config(config: Any) -> HealthPolicy | None:
    # 根据 config 识别可提前完成的路径，避免继续执行后续步骤
    if config is None:
        # 将 此分支约定的值 交还调用方，作为 policy_from_config 的处理结果
        return None
    # 用 isinstance、config、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(config, dict):
        # 终止 policy_from_config 此条失败路径，将异常交给调用方决定后续处理
        raise ValueError("enterprise config must be an object")
    # 根据 CONFIG_KEY、config 识别可提前完成的路径，避免继续执行后续步骤
    if CONFIG_KEY not in config:
        # 将 此分支约定的值 交还调用方，作为 policy_from_config 的处理结果
        return None
    # 将 HealthPolicy.model_validate、config、CONFIG_KEY 交还调用方，作为 policy_from_config 的处理结果
    return HealthPolicy.model_validate(config[CONFIG_KEY])


# 定义函数 runtime_policy，接收 config
def runtime_policy(config: Any) -> HealthPolicy | None:
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 将 policy_from_config、config 交还调用方，作为 runtime_policy 的处理结果
        return policy_from_config(config)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ValueError:
        # Do not log the enterprise config: other sections may contain private data.
        logger.warning("account_health_policy_invalid: using original account checks")
        # 将 此分支约定的值 交还调用方，作为 runtime_policy 的处理结果
        return None


# 定义异步函数 load_policy，接收 db, enterprise_id
async def load_policy(db: AsyncSession, enterprise_id: int) -> HealthPolicy | None:
    # Read once per selection, not once per candidate. A current read observes
    # edits even if earlier admission queries established a MySQL RR snapshot.
    config = await db.scalar(select(Enterprise.config).where(Enterprise.id == enterprise_id).with_for_update(read=True))
    # 将 runtime_policy、config 交还调用方，作为 load_policy 的处理结果
    return runtime_policy(config)
