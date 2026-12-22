"""
应用核心配置模块.

该模块负责从环境变量和 .env 文件中加载应用的所有配置项,包括数据库连接参数,
JWT 认证密钥,Redis 缓存配置,CORS 跨域设置等.通过 Pydantic 的 BaseSettings
实现类型安全的配置管理,所有敏感信息均从环境变量读取,确保生产环境的安全性.

使用方式:
    from app.core.config import settings
    db_url = settings.database_url
"""

# 模块说明：实现 config 的职责、边界和可观察行为。

# 装配 base64 依赖，使 config 使用标准接口完成其职责
import base64

# A fixed budget value is shared by engine construction and local resource reporting.
from dataclasses import dataclass

# 装配 Decimal 依赖，使 config 使用标准接口完成其职责
from decimal import Decimal

# 装配 json 依赖，使 config 使用标准接口完成其职责
import json

# 装配 os 依赖，使 config 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 config 使用标准接口完成其职责
from pathlib import Path
import secrets

# 跨字段配置校验返回同一 Settings 实例。
from typing import Self

# 装配 dotenv_values, load_dotenv 依赖，使 config 使用标准接口完成其职责
from dotenv import dotenv_values, load_dotenv

# Export limits must be positive at startup, rather than silently disabling protection.
from pydantic import Field, SecretStr, field_validator, model_validator

# 依赖 pydantic_settings 的正式接口处理输入结构和字段约束
from pydantic_settings import BaseSettings, SettingsConfigDict

# Calendar configuration is validated at startup before any jobs can run.
from app.utils.business_calendar import timezone_name


# 加载 .env 文件(如果存在)
load_dotenv()


@dataclass(frozen=True)
class DatabasePoolBudget:
    """Resolved per-process pool sizes within the configured total connection budget."""

    # Auxiliary pools reserve connections from the same per-process ceiling as business work.
    main_size: int
    # 固定 main_overflow 的字段类型边界，供构造与后续校验保持一致
    main_overflow: int
    # 固定 audit_size 的字段类型边界，供构造与后续校验保持一致
    audit_size: int
    # 保存 licensing_size 的阶段状态，供 config 后续判断与输出复用
    licensing_size: int = 0

    @property
    def total(self) -> int:
        """Return the complete per-process connection ceiling."""
        # Never add auxiliary reservations again outside this resolved budget.
        return self.main_size + self.main_overflow + self.audit_size + self.licensing_size


# 敏感配置项的硬编码默认值(仅用于开发环境)
# 生产环境必须通过 .env 文件或环境变量覆盖这些值
_INSECURE_DEFAULTS = {
    "SECRET_KEY": "ai-quota-platform-secret-key-2024",
    "JWT_SECRET_KEY": "jwt-secret-key-2024",
    "MYSQL_USER": "root",
    "MYSQL_PASSWORD": "root",
    "REDIS_PASSWORD": "redis",
    "CORS_ORIGINS": "*",
}


# 业务意图：检查配置项是否通过环境变量或 .env 文件显式配置.
# Match the public sample strings even in compiled distributions without .env.example.
_SIGNING_KEY_DEFAULTS = frozenset(
    {
        _INSECURE_DEFAULTS["SECRET_KEY"],
        _INSECURE_DEFAULTS["JWT_SECRET_KEY"],
        "your-secret-key-here-change-in-production",
        "your-jwt-secret-key-here-change-in-production",
    }
)


def _validate_signing_material(name: str, value: str) -> None:
    """Validate a configured signing key without logging or rewriting its contents."""
    key = value.strip()
    if key in _SIGNING_KEY_DEFAULTS:
        raise ValueError(f"{name} must not use a default or example value")
    if len(key.encode("utf-8")) < 32:
        raise ValueError(f"{name} must contain at least 32 bytes")


def _is_env_configured(key: str) -> bool:
    """检查配置项是否通过环境变量或 .env 文件显式配置.

    优先级:环境变量 > .env 文件 > 默认值

    Args:
        key: 配置项名称

    Returns:
        True 如果配置项已通过环境变量或 .env 文件设置
    """
    # 1. 检查环境变量(最高优先级)
    if key in os.environ:
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return True

    # 2. 检查 .env 文件
    env_file = Path(".env")
    # 根据 env_file.exists() 选择对应业务分支。
    if env_file.exists():
        # 调用 dotenv_values 获取 env_values，供后续业务分支继续处理。
        env_values = dotenv_values(env_file)
        # 根据 key in env_values 选择对应业务分支。
        if key in env_values:
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return True

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return False


# 业务意图：检查是否仍在使用不安全的默认配置值.
def _check_insecure_defaults() -> list[str]:
    """检查是否仍在使用不安全的默认配置值.

    Returns:
        未配置的敏感配置项列表
    """
    # 准备 unconfigured，作为当前流程的中间状态或输出数据。
    unconfigured = []
    # 遍历 _INSECURE_DEFAULTS.items()，逐项执行当前集合的处理逻辑。
    for key, default_value in _INSECURE_DEFAULTS.items():
        # 调用 get 获取 current_value，供后续业务分支继续处理。
        current_value = os.environ.get(key)
        # 根据 current_value is None or current_value == default_value 选择对应业务分支。
        if current_value is None or current_value == default_value:
            # 调用 append 完成当前阶段的外部交互或状态处理。
            unconfigured.append(key)
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return unconfigured


# 业务意图：应用配置类,从环境变量和 .env 文件读取所有配置信息.
class Settings(BaseSettings):
    """应用配置类,从环境变量和 .env 文件读取所有配置信息.

    该类继承自 Pydantic 的 BaseSettings,支持自动从环境变量加载配置值.
    开发环境可用 tools/init_dev_env.py 创建私有配置。各角色使用相同的独立签名密钥。
    生产部署必须显式设置密钥和连接凭据。
    """

    # 调用 SettingsConfigDict 获取 model_config，供后续业务分支继续处理。
    model_config = SettingsConfigDict(env_file=".env", extra="allow", hide_input_in_errors=True)

    def __repr_args__(self) -> tuple[tuple[str, object], ...]:
        """Avoid printing credentials, database addresses or arbitrary extra .env fields."""
        return (("DEBUG", self.DEBUG),)

    # 运行时展示版本与 pyproject.toml 发布版本一致，用于健康探针和接口版本标识。
    APP_VERSION: str = "1.12.10"

    # Default captured by new enterprises; existing enterprise and rule snapshots stay unchanged.
    BUSINESS_TIMEZONE: str = "Asia/Shanghai"

    @field_validator("BUSINESS_TIMEZONE")
    @classmethod
    def validate_business_timezone(cls, value: str) -> str:
        """Reject unknown business timezones during startup."""
        # Server local time and browser settings are never a fallback business calendar.
        return timezone_name(value)

    # 准备 DEBUG，作为当前流程的中间状态或输出数据。
    DEBUG: bool = False
    # 经 4 vCPU / 8 GiB 混合 SSE 验证的 API 进程数；开发热重载仍只启动一个 worker。
    WEB_CONCURRENCY: int = Field(default=3, ge=1, le=32)
    # 准备 SECRET_KEY，作为当前流程的中间状态或输出数据。
    SECRET_KEY: str = "ai-quota-platform-secret-key-2024"
    # 准备 JWT_SECRET_KEY，作为当前流程的中间状态或输出数据。
    JWT_SECRET_KEY: str = "jwt-secret-key-2024"
    JWT_REFRESH_SECRET_KEY: str = Field(default="", repr=False)
    # 重建后失效旧身份令牌；所有角色共享 Unix 秒截止，0 保持未重建环境行为。
    AUTH_TOKEN_NOT_BEFORE: int = Field(default=0, ge=0)
    # 准备 JWT_ACCESS_TOKEN_EXPIRES，作为当前流程的中间状态或输出数据。
    JWT_ACCESS_TOKEN_EXPIRES: int = 1800
    # 准备 ACCESS_KEY_PEPPERS_JSON，作为当前流程的中间状态或输出数据。
    ACCESS_KEY_PEPPERS_JSON: str = ""
    # 准备 ACCESS_KEY_ACTIVE_PEPPER_ID，作为当前流程的中间状态或输出数据。
    ACCESS_KEY_ACTIVE_PEPPER_ID: str = ""

    # 准备 MYSQL_HOST，作为当前流程的中间状态或输出数据。
    MYSQL_HOST: str = "localhost"
    # 准备 MYSQL_PORT，作为当前流程的中间状态或输出数据。
    MYSQL_PORT: int = 3306
    # 准备 MYSQL_USER，作为当前流程的中间状态或输出数据。
    MYSQL_USER: str = "root"
    # 准备 MYSQL_PASSWORD，作为当前流程的中间状态或输出数据。
    MYSQL_PASSWORD: str = "root"
    # 准备 MYSQL_DB，作为当前流程的中间状态或输出数据。
    MYSQL_DB: str = "tokenplatform"

    # 准备 CORS_ORIGINS，作为当前流程的中间状态或输出数据。
    CORS_ORIGINS: str = "*"
    # 准备 API_URL_PREFIX，作为当前流程的中间状态或输出数据。
    API_URL_PREFIX: str = "/api/v1"
    # 准备 FRONTEND_URL，作为当前流程的中间状态或输出数据。
    FRONTEND_URL: str = "http://localhost:5173"

    # 准备 REDIS_HOST，作为当前流程的中间状态或输出数据。
    REDIS_HOST: str = "localhost"
    # 准备 REDIS_PORT，作为当前流程的中间状态或输出数据。
    REDIS_PORT: int = 6379
    # 准备 REDIS_DB，作为当前流程的中间状态或输出数据。
    REDIS_DB: int = 0
    # 准备 REDIS_PASSWORD，作为当前流程的中间状态或输出数据。
    REDIS_PASSWORD: str = "redis"
    # 每个进程独立限额；禁止 0 触发 redis-py 的无界连接池语义。
    REDIS_MAX_CONNECTIONS: int = Field(default=20, ge=1)
    # 仅限制池满时的异步排队；调用方较短的超时或取消仍优先生效。
    REDIS_POOL_TIMEOUT: float = Field(default=5.0, gt=0, le=300, allow_inf_nan=False)
    # Redis 建连、命令、健康检查与重连是不同预算，均按进程启动配置生效。
    REDIS_CONNECT_TIMEOUT: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 REDIS_SOCKET_TIMEOUT，供 config 后续步骤使用
    REDIS_SOCKET_TIMEOUT: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 REDIS_HEALTH_CHECK_INTERVAL，供 config 后续步骤使用
    REDIS_HEALTH_CHECK_INTERVAL: float = Field(default=30.0, ge=0, allow_inf_nan=False)
    # 经 Field 取得 REDIS_RECONNECT_INTERVAL_SECONDS，供 config 后续步骤使用
    REDIS_RECONNECT_INTERVAL_SECONDS: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 REDIS_CLOSE_TIMEOUT，供 config 后续步骤使用
    REDIS_CLOSE_TIMEOUT: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    # 本地 IP 降级缓存必须有界，空闲保留时间至少覆盖现有 60 秒限流窗口。
    REDIS_LOCAL_RATE_CACHE_MAX_ENTRIES: int = Field(default=10000, ge=1)
    # 经 Field 取得 REDIS_LOCAL_RATE_CACHE_TTL_SECONDS，供 config 后续步骤使用
    REDIS_LOCAL_RATE_CACHE_TTL_SECONDS: int = Field(default=120, ge=60)

    # 上游 HTTP 池由每个 API worker 共享；总连接包含正在输出的流式请求。
    UPSTREAM_HTTP_MAX_CONNECTIONS: int = Field(default=100, ge=1)
    # 仅限制空闲保活连接，设为 0 可停用空闲连接复用。
    UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS: int = Field(default=20, ge=0)
    # 使用实测的 2 秒空闲保活，不限制已建立的流式响应持续时间。
    UPSTREAM_HTTP_KEEPALIVE_EXPIRY: float = Field(default=2.0, gt=0, allow_inf_nan=False)
    # 池满后等待空闲连接的秒数，仍受本次请求更短的剩余时间约束。
    UPSTREAM_HTTP_POOL_TIMEOUT: float = Field(default=5.0, gt=0, le=300, allow_inf_nan=False)
    # 供应商超时先夹在可配置范围内，再服从本次 attempt 剩余预算；连接等待独立限制。
    UPSTREAM_HTTP_CONNECT_TIMEOUT: float = Field(default=10.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT，供 config 后续步骤使用
    UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT: float = Field(default=0.1, gt=0, allow_inf_nan=False)
    # 经 Field 取得 UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT，供 config 后续步骤使用
    UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT: float = Field(default=300.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 GATEWAY_ATTEMPT_DEADLINE_SECONDS，供 config 后续步骤使用
    GATEWAY_ATTEMPT_DEADLINE_SECONDS: float = Field(default=300.0, gt=0, allow_inf_nan=False)
    # Only stalled downstream sends expire; active long streams keep their existing accounting lifetime.
    GATEWAY_SEND_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0, le=300, allow_inf_nan=False)
    # 活动流总响应字节仍有上限；事件上限单独控制 SSE 解析缓冲，不代表 token 数。
    UPSTREAM_HTTP_MAX_RESPONSE_BYTES: int = Field(default=16 * 1024 * 1024, ge=1)
    # 经 Field 取得 UPSTREAM_SSE_EVENT_MAX_BYTES，供 config 后续步骤使用
    UPSTREAM_SSE_EVENT_MAX_BYTES: int = Field(default=16 * 1024 * 1024, ge=1)

    # 心跳及其执行预算共享同一周期；所有活跃责任租约必须覆盖至少两个周期。
    GATEWAY_HEARTBEAT_INTERVAL_SECONDS: float = Field(default=15.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 GATEWAY_RESOURCE_LEASE_SECONDS，供 config 后续步骤使用
    GATEWAY_RESOURCE_LEASE_SECONDS: int = Field(default=120, ge=1)
    # 经 Field 取得 GATEWAY_QUOTA_RESERVATION_SECONDS，供 config 后续步骤使用
    GATEWAY_QUOTA_RESERVATION_SECONDS: int = Field(default=600, ge=1)
    # 经 Field 取得 USER_REQUEST_LEASE_TTL_SECONDS，供 config 后续步骤使用
    USER_REQUEST_LEASE_TTL_SECONDS: int = Field(default=3600, ge=60)
    # unknown 保留窗口只决定恢复期限；到期仍走既有估算/结算流程，不直接免除责任。
    GATEWAY_UNKNOWN_USAGE_TTL_SECONDS: int = Field(default=86400, ge=1)
    # 准入时冻结到上下文与重试快照；变更配置不重写已接收请求的尝试上限。
    GATEWAY_MAX_BILLABLE_ATTEMPTS: int = Field(default=3, ge=1)

    # 错误映射属于可降级读取；短预算独立于业务 Redis 池等待，失败继续透传原错误。
    ERROR_MAPPING_REDIS_TIMEOUT_SECONDS: float = Field(default=0.2, gt=0, allow_inf_nan=False)
    # 经 Field 取得 ERROR_MAPPING_DB_TIMEOUT_SECONDS，供 config 后续步骤使用
    ERROR_MAPPING_DB_TIMEOUT_SECONDS: float = Field(default=1.0, gt=0, allow_inf_nan=False)
    # 填充锁覆盖数据库读取和 Redis 往返，等待窗口须允许同一填充任务完成发布。
    ERROR_MAPPING_FILL_LOCK_SECONDS: float = Field(default=2.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 ERROR_MAPPING_FILL_WAIT_SECONDS，供 config 后续步骤使用
    ERROR_MAPPING_FILL_WAIT_SECONDS: float = Field(default=2.2, gt=0, allow_inf_nan=False)
    # 审计写库超时后沿用持久化 spool；响应捕获只保留有界错误前缀。
    REQUEST_AUDIT_DB_TIMEOUT_SECONDS: float = Field(default=1.0, gt=0, allow_inf_nan=False)
    # 经 Field 取得 REQUEST_AUDIT_RESPONSE_MAX_BYTES，供 config 后续步骤使用
    REQUEST_AUDIT_RESPONSE_MAX_BYTES: int = Field(default=1024 * 1024, ge=1)

    # 探针预算限制连接等待与检查开销；缓存仅在当前 API 进程内共享。
    HEALTH_CHECK_TIMEOUT_SECONDS: float = Field(default=1.0, gt=0, le=10, allow_inf_nan=False)
    # 经 Field 取得 HEALTH_CHECK_CACHE_SECONDS，供 config 后续步骤使用
    HEALTH_CHECK_CACHE_SECONDS: float = Field(default=2.0, ge=0, le=30, allow_inf_nan=False)
    # Poller 使用共享任务进度判断；启动宽限期必须绑定固定部署启动时间。
    POLLER_HEALTH_TIMEOUT_SECONDS: float = Field(default=5.0, gt=0, le=30, allow_inf_nan=False)
    # 经 Field 取得 POLLER_HEALTH_STARTUP_GRACE_SECONDS，供 config 后续步骤使用
    POLLER_HEALTH_STARTUP_GRACE_SECONDS: int = Field(default=120, ge=0, le=3600)
    # 经 Field 取得 POLLER_HEALTH_FAILURE_THRESHOLD，供 config 后续步骤使用
    POLLER_HEALTH_FAILURE_THRESHOLD: int = Field(default=3, ge=1, le=100)
    # 经 Field 取得 POLLER_HEALTH_STALE_INTERVALS，供 config 后续步骤使用
    POLLER_HEALTH_STALE_INTERVALS: int = Field(default=3, ge=1, le=100)
    # 经 Field 取得 POLLER_HEALTH_MIN_SUCCESS_AGE_SECONDS，供 config 后续步骤使用
    POLLER_HEALTH_MIN_SUCCESS_AGE_SECONDS: int = Field(default=300, ge=1, le=86400)

    # API processes never host business loops. Poller replicas coordinate in MySQL.
    POLLER_LEASE_SECONDS: int = 120
    # 准备 POLLER_RETRY_SECONDS，作为当前流程的中间状态或输出数据。
    POLLER_RETRY_SECONDS: int = 5
    # Poller 连接池必须有界，0 在 SQLAlchemy 中会关闭池大小限制。
    POLLER_DB_POOL_SIZE: int = Field(default=5, ge=1)
    # 禁止 -1 的无限溢出连接，整体预算按进程数量乘算。
    POLLER_DB_MAX_OVERFLOW: int = Field(default=5, ge=0)
    # 准备 POLLER_GRACEFUL_SHUTDOWN_SECONDS，作为当前流程的中间状态或输出数据。
    POLLER_GRACEFUL_SHUTDOWN_SECONDS: int = 60
    # 准备 POLLER_ENABLED_JOBS，作为当前流程的中间状态或输出数据。
    POLLER_ENABLED_JOBS: str = (
        "business-outbox,reservation-expiry,quota-cycles,unknown-usage-deadlines,"
        "costing-compensation,subscription-lifecycle,subscription-closing,gateway-recovery,"
        "account-quota-poll,local-inference-health,local-model-sync,enterprise-alerting,"
        "token-cleanup,exports,sla-operations,archive-lifecycle,gateway-settlement"
    )
    # 保存 AUDIT_CONSUMER_ENABLED_JOBS 的阶段状态，供 config 后续判断与输出复用
    AUDIT_CONSUMER_ENABLED_JOBS: str = "audit-outbox,request-audit,content-integrity,audit-compliance"
    # 保存 AUDIT_CONSUMER_DISABLED_JOBS 的阶段状态，供 config 后续判断与输出复用
    AUDIT_CONSUMER_DISABLED_JOBS: str = ""
    # 经 Field 取得 MANAGEMENT_DB_POOL_SIZE，供 config 后续步骤使用
    MANAGEMENT_DB_POOL_SIZE: int = Field(default=6, ge=1)
    # 经 Field 取得 MANAGEMENT_DB_MAX_OVERFLOW，供 config 后续步骤使用
    MANAGEMENT_DB_MAX_OVERFLOW: int = Field(default=2, ge=0)
    # 经 Field 取得 GATEWAY_DB_POOL_SIZE，供 config 后续步骤使用
    GATEWAY_DB_POOL_SIZE: int = Field(default=12, ge=1)
    # 经 Field 取得 GATEWAY_DB_MAX_OVERFLOW，供 config 后续步骤使用
    GATEWAY_DB_MAX_OVERFLOW: int = Field(default=4, ge=0)
    # 经 Field 取得 AUDIT_DB_POOL_SIZE，供 config 后续步骤使用
    AUDIT_DB_POOL_SIZE: int = Field(default=3, ge=1)
    # 经 Field 取得 AUDIT_DB_MAX_OVERFLOW，供 config 后续步骤使用
    AUDIT_DB_MAX_OVERFLOW: int = Field(default=1, ge=0)
    # 经 Field 取得 AUDIT_CONSUMER_DB_POOL_SIZE，供 config 后续步骤使用
    AUDIT_CONSUMER_DB_POOL_SIZE: int = Field(default=3, ge=1)
    # 经 Field 取得 AUDIT_CONSUMER_DB_MAX_OVERFLOW，供 config 后续步骤使用
    AUDIT_CONSUMER_DB_MAX_OVERFLOW: int = Field(default=1, ge=0)
    # 保存 GATEWAY_ASYNC_SETTLEMENT_ENABLED 的阶段状态，供 config 后续判断与输出复用
    GATEWAY_ASYNC_SETTLEMENT_ENABLED: bool = False
    # 经 Field 取得 GATEWAY_SETTLEMENT_INTERVAL_SECONDS，供 config 后续步骤使用
    GATEWAY_SETTLEMENT_INTERVAL_SECONDS: int = Field(default=1, ge=1)
    # 经 Field 取得 GATEWAY_SETTLEMENT_LEASE_SECONDS，供 config 后续步骤使用
    GATEWAY_SETTLEMENT_LEASE_SECONDS: int = Field(default=60, ge=1)
    # 经 Field 取得 GATEWAY_SETTLEMENT_MAX_ATTEMPTS，供 config 后续步骤使用
    GATEWAY_SETTLEMENT_MAX_ATTEMPTS: int = Field(default=12, ge=1)
    # 经 Field 取得 REQUEST_AUDIT_EVENT_MAX_BYTES，供 config 后续步骤使用
    REQUEST_AUDIT_EVENT_MAX_BYTES: int = Field(default=4 * 1024 * 1024, ge=1024)
    # 经 Field 取得 REQUEST_AUDIT_SPOOL_MAX_BYTES，供 config 后续步骤使用
    REQUEST_AUDIT_SPOOL_MAX_BYTES: int = Field(default=1024 * 1024 * 1024, ge=1024)
    # 经 Field 取得 REQUEST_AUDIT_SPOOL_MAX_FILES，供 config 后续步骤使用
    REQUEST_AUDIT_SPOOL_MAX_FILES: int = Field(default=100000, ge=1)
    # 经 Field 取得 REQUEST_AUDIT_ALERT_INTERVAL_SECONDS，供 config 后续步骤使用
    REQUEST_AUDIT_ALERT_INTERVAL_SECONDS: float = Field(default=60.0, gt=0, allow_inf_nan=False)
    # 准备 POLLER_DISABLED_JOBS，作为当前流程的中间状态或输出数据。
    POLLER_DISABLED_JOBS: str = ""
    # 准备 POLLER_EMPTY_LOG_EVERY，作为当前流程的中间状态或输出数据。
    POLLER_EMPTY_LOG_EVERY: int = 10
    # 准备 POLLER_ITEM_LOG_REPEAT_SECONDS，作为当前流程的中间状态或输出数据。
    POLLER_ITEM_LOG_REPEAT_SECONDS: int = 1800

    # 公开上传目录由环境配置控制；默认保留原目录以兼容已有部署。
    UPLOAD_DIR: str = "uploads"
    # 准备 BRAND_ASSET_OBJECT_ROOT，作为当前流程的中间状态或输出数据。
    BRAND_ASSET_OBJECT_ROOT: str = "runtime/brand-objects"
    # 准备 BRAND_CACHE_TTL_SECONDS，作为当前流程的中间状态或输出数据。
    BRAND_CACHE_TTL_SECONDS: int = 300
    # 准备 BRAND_DOMAIN_VERIFIER_SECRET，作为当前流程的中间状态或输出数据。
    BRAND_DOMAIN_VERIFIER_SECRET: str = ""

    # 每 worker 总额度 24+8=32；预留审计 8 后主池为 24+0，连接均按需建立。
    DB_POOL_SIZE: int = Field(default=24, ge=1)
    # 这是拆分前的额度，审计池不能在 32 个连接之外再额外增加连接。
    DB_MAX_OVERFLOW: int = Field(default=8, ge=0)
    # 默认显式预留实测审计额度 8；设 0 仍可自动分配，Poller 不另建审计池。
    REQUEST_AUDIT_DB_POOL_SIZE: int = Field(default=8, ge=0)
    # Admission may run while a business transaction holds a main-pool connection.
    LICENSING_DB_POOL_SIZE: int = Field(default=1, ge=1)
    # 准备 DB_POOL_RECYCLE，作为当前流程的中间状态或输出数据。
    DB_POOL_RECYCLE: int = 3600
    # 实测池等待上限为 60 秒；更短的请求阶段期限仍优先，不延长输入队列或首字目标。
    DB_POOL_TIMEOUT: int = Field(default=60, ge=1, le=300)

    # 准备 DELETE_MODE，作为当前流程的中间状态或输出数据。
    DELETE_MODE: str = "physical"

    # 仅在没有启用且未删除的系统管理员时使用；用户名与密码均须显式配置。
    INIT_ADMIN_USERNAME: str | None = None
    # 准备 INIT_ADMIN_PASSWORD，作为当前流程的中间状态或输出数据。
    INIT_ADMIN_PASSWORD: str | None = None

    # 登录频率限制(每分钟最大尝试次数)
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 10
    # Per-source failures and distinct failed accounts share an hour of history across password/OTP checks.
    AUTH_FAILURE_IP_LIMIT: int = Field(default=20, ge=1, le=100000)
    # 经 Field 取得 AUTH_FAILURE_IP_ACCOUNT_LIMIT，供 config 后续步骤使用
    AUTH_FAILURE_IP_ACCOUNT_LIMIT: int = Field(default=8, ge=2, le=1000)
    # Network association covers IPv4 /24 and IPv6 /64 sources with a wider allowance for shared networks.
    AUTH_FAILURE_NETWORK_LIMIT: int = Field(default=100, ge=1, le=1000000)
    # 经 Field 取得 AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT，供 config 后续步骤使用
    AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT: int = Field(default=40, ge=2, le=1000)
    # Daily account history is independent of successful logins and the existing five-failure lockout.
    AUTH_FAILURE_ACCOUNT_LIMIT: int = Field(default=10, ge=1, le=100000)
    # Repeated threshold breaches double the delay up to this cap, with escalation retained for one day.
    AUTH_COOLDOWN_BASE_SECONDS: int = Field(default=60, ge=1, le=1800)
    # 经 Field 取得 AUTH_COOLDOWN_MAX_SECONDS，供 config 后续步骤使用
    AUTH_COOLDOWN_MAX_SECONDS: int = Field(default=1800, ge=1800, le=86400)
    # Employee SSO requires an explicit list of exact IdP hostnames; empty denies outbound OAuth/OIDC.
    OAUTH_ALLOWED_HOSTS: str = ""
    # 员工 SSO 的 OAuth/OIDC 外连超时（秒）。
    SSO_OAUTH_HTTP_TIMEOUT_SECONDS: int = 15
    # 全局速率限制(每分钟最大请求数,按客户端IP)
    GLOBAL_RATE_LIMIT_PER_MINUTE: int = 200

    # 审计日志敏感字段脱敏配置
    AUDIT_MASK_FIELDS: str = "password,token,api_key,secret,secret_key,api_key_encryption_key"

    # 操作注释配置
    OPERATION_COMMENT_REQUIRED: bool = True  # 操作注释是否必填

    # The worker scans frequently; each source owns its actual polling cadence.
    ACCOUNT_QUOTA_POLL_SCAN_SECONDS: int = 15
    # 准备 ACCOUNT_QUOTA_POLL_CONCURRENCY，作为当前流程的中间状态或输出数据。
    ACCOUNT_QUOTA_POLL_CONCURRENCY: int = 10
    # 准备 ACCOUNT_QUOTA_POLL_LEASE_SECONDS，作为当前流程的中间状态或输出数据。
    ACCOUNT_QUOTA_POLL_LEASE_SECONDS: int = 60
    # 准备 RESERVATION_SWEEPER_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    RESERVATION_SWEEPER_INTERVAL_SECONDS: int = 30
    # 准备 RESERVATION_SWEEPER_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    RESERVATION_SWEEPER_BATCH_SIZE: int = 500
    # 准备 QUOTA_CYCLE_POLL_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    QUOTA_CYCLE_POLL_INTERVAL_SECONDS: int = 30
    # 准备 AUDIT_OUTBOX_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    AUDIT_OUTBOX_INTERVAL_SECONDS: int = 2
    # 准备 AUDIT_OUTBOX_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    AUDIT_OUTBOX_BATCH_SIZE: int = 100
    # 准备 REQUEST_AUDIT_SPOOL_DIRECTORY，作为当前流程的中间状态或输出数据。
    REQUEST_AUDIT_SPOOL_DIRECTORY: str = "runtime/request-audit-spool"
    # 准备 CONTENT_INTEGRITY_ANCHOR_DIRECTORY，作为当前流程的中间状态或输出数据。
    CONTENT_INTEGRITY_ANCHOR_DIRECTORY: str = ""
    # 调用 SecretStr 获取 CONTENT_INTEGRITY_ANCHOR_KEYS，供后续业务分支继续处理。
    CONTENT_INTEGRITY_ANCHOR_KEYS: SecretStr = SecretStr("")
    # 准备 CONTENT_INTEGRITY_ACTIVE_KEY_ID，作为当前流程的中间状态或输出数据。
    CONTENT_INTEGRITY_ACTIVE_KEY_ID: str = "v1"
    # 准备 CONTENT_INTEGRITY_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    CONTENT_INTEGRITY_INTERVAL_SECONDS: int = 300
    # 准备 OUTBOX_DISPATCH_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    OUTBOX_DISPATCH_INTERVAL_SECONDS: int = 15
    # 准备 COSTING_COMPENSATION_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    COSTING_COMPENSATION_INTERVAL_SECONDS: int = 15
    # 准备 SUBSCRIPTION_LIFECYCLE_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_LIFECYCLE_INTERVAL_SECONDS: int = 15
    # 准备 SUBSCRIPTION_CLOSING_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_CLOSING_INTERVAL_SECONDS: int = 15
    # 准备 GATEWAY_RECOVERY_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    GATEWAY_RECOVERY_INTERVAL_SECONDS: int = 15
    # 准备 UNKNOWN_USAGE_DEADLINE_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    UNKNOWN_USAGE_DEADLINE_INTERVAL_SECONDS: int = 15
    # 准备 ENTERPRISE_ALERTING_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    ENTERPRISE_ALERTING_INTERVAL_SECONDS: int = 15
    # 准备 EXPORT_SCHEDULE_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    EXPORT_SCHEDULE_INTERVAL_SECONDS: int = 15
    # 准备 AUDIT_COMPLIANCE_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    AUDIT_COMPLIANCE_INTERVAL_SECONDS: int = 15
    # 准备 LOCAL_INFERENCE_MODEL_SYNC_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    LOCAL_INFERENCE_MODEL_SYNC_INTERVAL_SECONDS: int = 15
    # 准备 LOCAL_INFERENCE_HEALTH_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    LOCAL_INFERENCE_HEALTH_INTERVAL_SECONDS: int = 60
    # 准备 LOCAL_INFERENCE_HEALTH_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    LOCAL_INFERENCE_HEALTH_BATCH_SIZE: int = 100
    # 准备 LOCAL_INFERENCE_HEALTH_CONCURRENCY，作为当前流程的中间状态或输出数据。
    LOCAL_INFERENCE_HEALTH_CONCURRENCY: int = 10
    # 准备 LOCAL_INFERENCE_MODEL_SYNC_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    LOCAL_INFERENCE_MODEL_SYNC_BATCH_SIZE: int = 10
    # 准备 LOCAL_INFERENCE_PROBE_LEASE_SECONDS，作为当前流程的中间状态或输出数据。
    LOCAL_INFERENCE_PROBE_LEASE_SECONDS: int = 300
    # 准备 LOCAL_INFERENCE_MODEL_SYNC_LEASE_SECONDS，作为当前流程的中间状态或输出数据。
    LOCAL_INFERENCE_MODEL_SYNC_LEASE_SECONDS: int = 300
    # 准备 SLA_OPERATIONS_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    SLA_OPERATIONS_INTERVAL_SECONDS: int = 15
    # 准备 TOKEN_CLEANUP_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    TOKEN_CLEANUP_INTERVAL_SECONDS: int = 3600
    # 准备 SUBSCRIPTION_MATERIALIZATION_HORIZON_DAYS，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_MATERIALIZATION_HORIZON_DAYS: int = 400
    # 准备 SUBSCRIPTION_LATE_ARRIVAL_GRACE_SECONDS，作为当前流程的中间状态或输出数据。
    SUBSCRIPTION_LATE_ARRIVAL_GRACE_SECONDS: int = 86400
    # 准备 OUTBOX_DISPATCH_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    OUTBOX_DISPATCH_BATCH_SIZE: int = 100
    # 准备 NOTIFICATION_ALLOWED_HOSTS，作为当前流程的中间状态或输出数据。
    NOTIFICATION_ALLOWED_HOSTS: str = ""
    # 准备 NOTIFICATION_HTTP_TIMEOUT_SECONDS，作为当前流程的中间状态或输出数据。
    NOTIFICATION_HTTP_TIMEOUT_SECONDS: int = 10
    # 准备 EXPORT_SCHEDULE_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    EXPORT_SCHEDULE_BATCH_SIZE: int = 20
    # R02：接收阶段先限额，再允许 JSON / multipart 解析。
    REQUEST_MODEL_MAX_BYTES: int = Field(default=16 * 1024 * 1024, ge=1024)
    # 经 Field 取得 REQUEST_BODY_MAX_BYTES，供 config 后续步骤使用
    REQUEST_BODY_MAX_BYTES: int = Field(default=4 * 1024 * 1024, ge=1024)
    # 经 Field 取得 REQUEST_BRANDING_MAX_BYTES，供 config 后续步骤使用
    REQUEST_BRANDING_MAX_BYTES: int = Field(default=6 * 1024 * 1024, ge=1024)
    # 经 Field 取得 REQUEST_PREVIEW_MAX_BYTES，供 config 后续步骤使用
    REQUEST_PREVIEW_MAX_BYTES: int = Field(default=5 * 1024 * 1024, ge=1024)
    # 接收及首次回放共用截止时间，不限制已读完输入后的业务或 SSE 总时长。
    REQUEST_BODY_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0, le=300, allow_inf_nan=False)
    # 经 Field 取得 REQUEST_BODY_MAX_CONCURRENT，供 config 后续步骤使用
    REQUEST_BODY_MAX_CONCURRENT: int = Field(default=8, ge=1, le=1024)
    # Model requests may wait without reading their bodies; active preparation keeps the original limit.
    REQUEST_BODY_MAX_QUEUED: int = Field(default=32, ge=0, le=1024)
    # Leave five seconds of the queued 20-second TTFT objective for preparation and upstream first content.
    REQUEST_BODY_QUEUE_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0, le=15, allow_inf_nan=False)
    # 原始正文责任保留至请求退出；这是每 worker 的字节预算，不是 JSON 对象或 RSS 上限。
    REQUEST_BODY_MAX_BUFFERED_BYTES: int = Field(default=128 * 1024 * 1024, ge=1024)

    # R05：每进程全生命周期名额，覆盖 SSE 与断开清理；32 是初始配置，必须按 Linux 实测调优。
    REQUEST_MAX_CONCURRENT: int = Field(default=32, ge=1, le=4096)
    # API/Poller 各用一个有界采样任务，日志仅包含汇总资源信息。
    RESOURCE_LOG_INTERVAL_SECONDS: float = Field(default=30, ge=5, le=3600)
    # 经 Field 取得 RESOURCE_SAMPLE_TIMEOUT_SECONDS，供 config 后续步骤使用
    RESOURCE_SAMPLE_TIMEOUT_SECONDS: float = Field(default=2, gt=0, le=10)

    # Optional diagnostics retain bounded timings only; turn off without changing admission or accounting.
    PERFORMANCE_OBSERVATION_ENABLED: bool = False
    # Only published route rules are shared; current publication and account eligibility stay live.
    ROUTING_SNAPSHOT_CACHE_ENABLED: bool = True
    # 经 Field 取得 PERFORMANCE_TRACE_SAMPLE_RATE，供 config 后续步骤使用
    PERFORMANCE_TRACE_SAMPLE_RATE: float = Field(default=0.01, ge=0, le=1, allow_inf_nan=False)
    # 经 Field 取得 PERFORMANCE_LOOP_INTERVAL_SECONDS，供 config 后续步骤使用
    PERFORMANCE_LOOP_INTERVAL_SECONDS: float = Field(default=0.25, ge=0.05, le=5, allow_inf_nan=False)

    # Shared query pages bound batch allocations; individual domains retain their own row ceilings.
    BULK_READ_BATCH_SIZE: int = Field(default=1000, ge=1, le=5000)
    # API and poller bulk operations share admission within each process.
    BULK_MAX_CONCURRENT: int = Field(default=2, ge=1)
    # One deadline covers nested preflight, calculation, generation and slow-client sends.
    BULK_TIMEOUT_SECONDS: float = Field(default=60, gt=0, le=300)
    # 完整计算累计输入预算；行数预算独立于宽 JSON 字段大小。
    BULK_MAX_INPUT_BYTES: int = Field(default=32 * 1024 * 1024, ge=1024)
    # 经 Field 取得 SLA_MAX_INPUT_ROWS，供 config 后续步骤使用
    SLA_MAX_INPUT_ROWS: int = Field(default=100000, ge=1)
    # 输出、邮件附件、冷归档解压分别限制，避免文件/压缩放大。
    EXPORT_MAX_FILE_BYTES: int = Field(default=64 * 1024 * 1024, ge=1024)
    # 经 Field 取得 EXPORT_MAX_ATTACHMENT_BYTES，供 config 后续步骤使用
    EXPORT_MAX_ATTACHMENT_BYTES: int = Field(default=10 * 1024 * 1024, ge=1)
    # 经 Field 取得 ARCHIVE_MAX_CONTENT_BYTES，供 config 后续步骤使用
    ARCHIVE_MAX_CONTENT_BYTES: int = Field(default=32 * 1024 * 1024, ge=1024)
    # 准备 EXPORT_OUTPUT_DIRECTORY，作为当前流程的中间状态或输出数据。
    EXPORT_OUTPUT_DIRECTORY: str = "uploads/exports"
    # 准备 ARCHIVE_INTERVAL_SECONDS，作为当前流程的中间状态或输出数据。
    ARCHIVE_INTERVAL_SECONDS: int = 3600
    # 准备 ARCHIVE_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    ARCHIVE_BATCH_SIZE: int = 500
    # 准备 ARCHIVE_MAX_BATCHES_PER_PASS，作为当前流程的中间状态或输出数据。
    ARCHIVE_MAX_BATCHES_PER_PASS: int = 20
    # 准备 ARCHIVE_COLD_ROOT，作为当前流程的中间状态或输出数据。
    ARCHIVE_COLD_ROOT: str = "var/archive"
    # 准备 AUDIT_COMPLIANCE_REPORT_ROOT，作为当前流程的中间状态或输出数据。
    AUDIT_COMPLIANCE_REPORT_ROOT: str = "var/audit-compliance-reports"
    # 准备 AUDIT_COMPLIANCE_REPORT_TTL_DAYS，作为当前流程的中间状态或输出数据。
    AUDIT_COMPLIANCE_REPORT_TTL_DAYS: int = 7
    # 准备 AUDIT_COMPLIANCE_JOB_BATCH_SIZE，作为当前流程的中间状态或输出数据。
    AUDIT_COMPLIANCE_JOB_BATCH_SIZE: int = 10
    # 准备 AUDIT_COMPLIANCE_MAX_REPORT_ROWS，作为当前流程的中间状态或输出数据。
    AUDIT_COMPLIANCE_MAX_REPORT_ROWS: int = Field(default=100000, ge=1)

    # SQL values are visible only in debug mode and redacted otherwise.
    SQL_ECHO: bool = False
    # 准备 REDIS_COMMAND_LOG，作为当前流程的中间状态或输出数据。
    REDIS_COMMAND_LOG: bool = False

    # Scheduled/background task diagnostics are isolated from application logs.
    SCHEDULED_TASK_LOG_DIRECTORY: str = "/var/log/bustoken-api/scheduled"
    # 准备 SCHEDULED_TASK_LOG_FILENAME，作为当前流程的中间状态或输出数据。
    SCHEDULED_TASK_LOG_FILENAME: str = "scheduled_tasks.log"
    # 准备 SCHEDULED_TASK_LOG_MAX_BYTES，作为当前流程的中间状态或输出数据。
    SCHEDULED_TASK_LOG_MAX_BYTES: int = 50 * 1024 * 1024
    # 准备 SCHEDULED_TASK_LOG_BACKUP_COUNT，作为当前流程的中间状态或输出数据。
    SCHEDULED_TASK_LOG_BACKUP_COUNT: int = 30
    # 准备 SCHEDULED_TASK_LOG_OUTPUT，作为当前流程的中间状态或输出数据。
    SCHEDULED_TASK_LOG_OUTPUT: str = "auto"
    # 准备 CONTENT_SAFETY_STREAM_MAX_BYTES，作为当前流程的中间状态或输出数据。
    CONTENT_SAFETY_STREAM_MAX_BYTES: int = 16 * 1024 * 1024
    # 准备 CONTENT_SAFETY_ALLOWED_HOSTS，作为当前流程的中间状态或输出数据。
    CONTENT_SAFETY_ALLOWED_HOSTS: str = ""
    # 准备 CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS，作为当前流程的中间状态或输出数据。
    CONTENT_SAFETY_ALLOW_PRIVATE_HOSTS: bool = False
    # Cloud checks use a separate per-worker budget; defaults match the former HTTPX client limits.
    CONTENT_SAFETY_HTTP_MAX_CONNECTIONS: int = Field(default=100, ge=1)
    # 经 Field 取得 CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS，供 config 后续步骤使用
    CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS: int = Field(default=20, ge=0)
    # Idle expiry must be finite; zero retained connections can instead disable reuse.
    CONTENT_SAFETY_HTTP_KEEPALIVE_EXPIRY: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    # Admin-owned HTTP/HTTPS egress for quota-source fetches. Empty keeps direct egress.
    OUTBOUND_PROXY_URL: str = ""

    # 审计隔离必须保留至少一个业务连接，不能通过配置静默扩大原有总上限。
    @model_validator(mode="after")
    def validate_request_audit_pool(self) -> Self:
        """Reject auxiliary reservations that exhaust API or Poller business capacity."""
        # Main, audit and licensing pools need independent capacity without increasing the ceiling.
        available = self.api_database_capacity - self.LICENSING_DB_POOL_SIZE
        # 用 available、self.REQUEST_AUDIT_DB_POOL_SIZE 守住此处前置约束，不满足合法路径时立即拒绝继续
        if available < 2 or available <= self.REQUEST_AUDIT_DB_POOL_SIZE:
            # 终止 validate_request_audit_pool 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError(
                "REQUEST_AUDIT_DB_POOL_SIZE and LICENSING_DB_POOL_SIZE must leave at least one main "
                "connection within DB_POOL_SIZE + DB_MAX_OVERFLOW (and one audit connection in automatic mode)"
            )
        # 用 self.LICENSING_DB_POOL_SIZE、self.POLLER_DB_POOL_SIZE、self.POLLER… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.POLLER_DB_POOL_SIZE + self.POLLER_DB_MAX_OVERFLOW <= self.LICENSING_DB_POOL_SIZE:
            # 终止 validate_request_audit_pool 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("LICENSING_DB_POOL_SIZE must leave a main connection within the Poller database budget")
        # 将 self 交还调用方，作为 validate_request_audit_pool 的处理结果
        return self

    @property
    def api_database_capacity(self) -> int:
        """Return the existing API connection ceiling before reserving audit capacity."""
        # Configuration validation, reservation and telemetry must use the same total.
        return self.DB_POOL_SIZE + self.DB_MAX_OVERFLOW

    @property
    def request_audit_pool_size(self) -> int:
        """Resolve an explicit reservation or a bounded share of the existing API budget."""
        # 保留显式配额；自动预留约三分之一、最多 64，避免固定小池限制并行审计及提交批次。
        if self.REQUEST_AUDIT_DB_POOL_SIZE:
            # 将 self.REQUEST_AUDIT_DB_POOL_SIZE 交还调用方，作为 request_audit_pool_size 的处理结果
            return self.REQUEST_AUDIT_DB_POOL_SIZE
        # 保存 total 的阶段状态，供 request_audit_pool_size 后续判断与输出复用
        total = self.api_database_capacity
        # 极小预算至少留一槽给主池；30 槽预留 10，200 槽预留 64，连接仍按需建立。
        return min(total - self.LICENSING_DB_POOL_SIZE - 1, 64, max(2, (total + 2) // 3))

    def database_pool_budget(
        self, role: str, *, separate_audit: bool, separate_licensing: bool = False
    ) -> DatabasePoolBudget:
        """Resolve construction and telemetry sizes without opening any connections."""

        # 复用共享边界 app.core.service_role，避免在本模块复制其规则
        from app.core.service_role import PROCESS_ROLES

        # 用 role、PROCESS_ROLES 守住此处前置约束，不满足合法路径时立即拒绝继续
        if role not in PROCESS_ROLES:
            # 终止 database_pool_budget 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError(f"Unknown database pool role: {role}")
        # 保存 licensing_size 的阶段状态，供 database_pool_budget 后续判断与输出复用
        licensing_size = self.LICENSING_DB_POOL_SIZE if separate_licensing else 0
        # 依据 role 区分处理路径，保证 database_pool_budget 只执行适用分支
        if role in {"management", "gateway", "audit", "audit-consumer"}:
            # 经 role.upper(…).replace 取得 prefix，供 database_pool_budget 后续步骤使用
            prefix = role.upper().replace("-", "_")
            # 经 getattr 取得 size，供 database_pool_budget 后续步骤使用
            size = getattr(self, f"{prefix}_DB_POOL_SIZE")
            # 保存 total 的阶段状态，供 database_pool_budget 后续判断与输出复用
            total = size + getattr(self, f"{prefix}_DB_MAX_OVERFLOW")
            # 保存 audit_size 的阶段状态，供 database_pool_budget 后续判断与输出复用
            audit_size = self.request_audit_pool_size if separate_audit and role == "gateway" else 0
            # 保存 remaining 的阶段状态，供 database_pool_budget 后续判断与输出复用
            remaining = total - licensing_size - audit_size
            # 用 remaining 守住此处前置约束，不满足合法路径时立即拒绝继续
            if remaining < 1:
                # 终止 database_pool_budget 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError(f"{role} database budget must leave at least one main connection")
            # 经 min 取得 main_size，供 database_pool_budget 后续步骤使用
            main_size = min(size, remaining)
            # 将 DatabasePoolBudget、main_size、audit_size、licensing_siz… 交还调用方，作为 database_pool_budget 的处理结果
            return DatabasePoolBudget(main_size, remaining - main_size, audit_size, licensing_size)
        # The remaining accepted role is Poller, which has no separate audit pool.
        capacity = self.POLLER_DB_POOL_SIZE + self.POLLER_DB_MAX_OVERFLOW - licensing_size
        # 经 min 取得 main_size，供 database_pool_budget 后续步骤使用
        main_size = min(self.POLLER_DB_POOL_SIZE, capacity)
        # 将 DatabasePoolBudget、main_size、licensing_size、capacity 交还调用方，作为 database_pool_budget 的处理结果
        return DatabasePoolBudget(main_size, capacity - main_size, 0, licensing_size)

    @model_validator(mode="after")
    def validate_upstream_http_pool(self) -> Self:
        """拒绝空闲连接上限大于总连接上限的配置。"""
        # 启动前显式拒绝矛盾配置，避免底层静默截断而掩盖配置错误。
        if self.UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS > self.UPSTREAM_HTTP_MAX_CONNECTIONS:
            # 终止 validate_upstream_http_pool 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS must not exceed UPSTREAM_HTTP_MAX_CONNECTIONS")
        # 将 self 交还调用方，作为 validate_upstream_http_pool 的处理结果
        return self

    @model_validator(mode="after")
    def validate_content_safety_http_pool(self) -> Self:
        """Reject inconsistent cloud pool limits before accepting traffic."""
        # Do not let HTTPX silently reduce a misconfigured keepalive budget.
        if self.CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS > self.CONTENT_SAFETY_HTTP_MAX_CONNECTIONS:
            # 终止 validate_content_safety_http_pool 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError(
                "CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS must not exceed CONTENT_SAFETY_HTTP_MAX_CONNECTIONS"
            )
        # 将 self 交还调用方，作为 validate_content_safety_http_pool 的处理结果
        return self

    @model_validator(mode="after")
    def validate_gateway_runtime_limits(self) -> Self:
        """拒绝无法完成续租或缓存填充的时序配置。"""
        # 读写超时下界大于上界会把供应商配置静默变成另一套含义。
        if self.UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT > self.UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT:
            # 终止 validate_gateway_runtime_limits 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("UPSTREAM_HTTP_MIN_REQUEST_TIMEOUT must not exceed UPSTREAM_HTTP_MAX_REQUEST_TIMEOUT")
        # 首次心跳等一个周期，续租最多再等一个周期，租约必须在此之后仍然有效。
        heartbeat_budget = 2 * self.GATEWAY_HEARTBEAT_INTERVAL_SECONDS
        # 逐轮处理 此处限定的输入，使 validate_gateway_runtime_limits 按声明的范围推进
        for name in (
            "GATEWAY_RESOURCE_LEASE_SECONDS",
            "GATEWAY_QUOTA_RESERVATION_SECONDS",
            "USER_REQUEST_LEASE_TTL_SECONDS",
        ):
            # 用 heartbeat_budget、getattr、self、name 守住此处前置约束，不满足合法路径时立即拒绝继续
            if getattr(self, name) <= heartbeat_budget:
                # 终止 validate_gateway_runtime_limits 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError(f"{name} must exceed twice GATEWAY_HEARTBEAT_INTERVAL_SECONDS")
        # 读锁响应和发布都可能消耗 Redis 预算，锁过短会造成重复填充而无法缓存。
        # 十进制比较避免 1.1 + 0.1 的浮点误差拒绝配置为 1.2 秒的合法等待窗口。
        redis_budget = Decimal(str(self.ERROR_MAPPING_REDIS_TIMEOUT_SECONDS))
        # 保存 fill_budget 的阶段状态，供 validate_gateway_runtime_limits 后续判断与输出复用
        fill_budget = Decimal(str(self.ERROR_MAPPING_DB_TIMEOUT_SECONDS)) + 2 * redis_budget
        # 为 fill_lock 保留十进制定点精度，使额度或金额计算遵守显式舍入边界
        fill_lock = Decimal(str(self.ERROR_MAPPING_FILL_LOCK_SECONDS))
        # 用 fill_budget、fill_lock 守住此处前置约束，不满足合法路径时立即拒绝继续
        if fill_budget >= fill_lock:
            # 终止 validate_gateway_runtime_limits 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("ERROR_MAPPING_FILL_LOCK_SECONDS must exceed database plus two Redis timeout budgets")
        # 用 Decimal、fill_lock、redis_budget、str、self.ERROR_MAPPING_FILL_WAIT_… 守住此处前置约束，不满足合法路径时立即拒绝继续
        if Decimal(str(self.ERROR_MAPPING_FILL_WAIT_SECONDS)) < fill_lock + redis_budget:
            # 终止 validate_gateway_runtime_limits 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("ERROR_MAPPING_FILL_WAIT_SECONDS must cover the fill lock and Redis timeout")
        # 将 self 交还调用方，作为 validate_gateway_runtime_limits 的处理结果
        return self

    # 业务意图：Reject invalid ownership and resource limits before starting a Poller.
    def validate_poller_config(self) -> None:
        """Reject invalid ownership and resource limits before starting a Poller."""

        # 根据 min(self.POLLER_LEASE_SECONDS, self.POLLER_RETRY_SECONDS, self.POLLER_DB_POOL_SIZ… 选择对应业务分支。
        if (
            min(
                self.POLLER_LEASE_SECONDS,
                self.POLLER_RETRY_SECONDS,
                self.POLLER_DB_POOL_SIZE,
                self.POLLER_GRACEFUL_SHUTDOWN_SECONDS,
                self.ACCOUNT_QUOTA_POLL_LEASE_SECONDS,
                self.LOCAL_INFERENCE_PROBE_LEASE_SECONDS,
                self.LOCAL_INFERENCE_MODEL_SYNC_LEASE_SECONDS,
                self.AUDIT_OUTBOX_BATCH_SIZE,
                self.POLLER_EMPTY_LOG_EVERY,
                self.POLLER_ITEM_LOG_REPEAT_SECONDS,
                self.ACCOUNT_QUOTA_POLL_CONCURRENCY,
                self.LOCAL_INFERENCE_HEALTH_BATCH_SIZE,
                self.LOCAL_INFERENCE_HEALTH_CONCURRENCY,
                self.LOCAL_INFERENCE_MODEL_SYNC_BATCH_SIZE,
            )
            <= 0
        ):
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("Poller leases, retry intervals, batch and pool sizes must be positive")
        # 准备 retired，作为当前流程的中间状态或输出数据。
        retired = {
            "ACCOUNT_PROBE_INTERVAL_SECONDS",
            "ACCOUNT_PROBE_PAGE_SIZE",
            "ACCOUNT_PROBE_PROVIDER_CONCURRENCY",
            "ACCOUNT_PROBE_PROVIDER_MIN_INTERVAL_SECONDS",
            "BACKGROUND_PIPELINE_INTERVAL_SECONDS",
            "LOCAL_INFERENCE_HEALTH_ENABLED",
            "BACKGROUND_WORKERS_ENABLED",
        }
        # 准备 supplied，作为当前流程的中间状态或输出数据。
        supplied = {key.upper() for key in (self.model_extra or {})} | set(os.environ)
        # 准备 obsolete，作为当前流程的中间状态或输出数据。
        obsolete = retired & supplied
        # 根据 obsolete 选择对应业务分支。
        if obsolete:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(
                "Retired Poller settings: "
                + ", ".join(sorted(obsolete))
                + ". Use per-job intervals and POLLER_ENABLED_JOBS/POLLER_DISABLED_JOBS; see docs/部署文档.md."
            )
        # 根据 self.POLLER_DB_MAX_OVERFLOW < 0 选择对应业务分支。
        if self.POLLER_DB_MAX_OVERFLOW < 0:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("POLLER_DB_MAX_OVERFLOW must be nonnegative")
        # 根据 self.SCHEDULED_TASK_LOG_OUTPUT not in {'auto', 'stdout', 'file'} 选择对应业务分支。
        if self.SCHEDULED_TASK_LOG_OUTPUT not in {"auto", "stdout", "file"}:
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError("SCHEDULED_TASK_LOG_OUTPUT must be auto, stdout or file")

    @model_validator(mode="after")
    def prepare_debug_refresh_key(self) -> Self:
        """A local debug process can start with an independent, ephemeral refresh key."""
        if self.DEBUG and not self.JWT_REFRESH_SECRET_KEY.strip():
            self.JWT_REFRESH_SECRET_KEY = secrets.token_urlsafe(48)
        return self

    def refresh_signing_key(self) -> str:
        """Use one independent key for refresh-token issuance, rotation and validation."""
        key = self.JWT_REFRESH_SECRET_KEY
        _validate_signing_material("JWT_REFRESH_SECRET_KEY", key)
        if key.strip() in {self.JWT_SECRET_KEY.strip(), self.SECRET_KEY.strip()}:
            raise ValueError("JWT_REFRESH_SECRET_KEY must be independent of JWT_SECRET_KEY and SECRET_KEY")
        return key

    # 业务意图：生产环境配置验证.
    def validate_production_config(self) -> None:
        """生产环境配置验证.

        在生产环境(DEBUG=False)下检查关键安全配置是否已通过 .env 文件或
        环境变量显式配置.未配置时抛出 ValueError 阻止启动.

        验证逻辑:
            1. 检查 .env 文件是否存在
            2. 检查每个敏感配置项是否已从环境变量或 .env 文件加载
            3. 检查配置值是否仍为不安全的默认值
        """
        # 根据 self.DEBUG 选择对应业务分支。
        if self.DEBUG:
            # Multiple roles must agree on keys. Never derive persisted credentials from a public example.
            try:
                _validate_signing_material("SECRET_KEY", self.SECRET_KEY)
                _validate_signing_material("JWT_SECRET_KEY", self.JWT_SECRET_KEY)
                if self.SECRET_KEY.strip() == self.JWT_SECRET_KEY.strip():
                    raise ValueError("JWT_SECRET_KEY must be independent of SECRET_KEY")
                self.refresh_signing_key()
            except ValueError as exc:
                raise ValueError(
                    f"{exc}. Configure the existing private .env or run python tools/init_dev_env.py "
                    "for a new development environment."
                ) from exc
            unconfigured = _check_insecure_defaults()
            # 根据 unconfigured 选择对应业务分支。
            if unconfigured:
                # 装配 logging 依赖，使 validate_production_config 使用标准接口完成其职责
                import logging

                # 调用 getLogger 获取 logger，供后续业务分支继续处理。
                logger = logging.getLogger(__name__)
                # 调用 warning 完成当前阶段的外部交互或状态处理。
                logger.warning(f"[开发环境警告] 以下配置使用了默认值,生产环境必须修改: {', '.join(unconfigured)}")
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return

        # 生产环境严格验证
        errors = []

        # 1. 检查 .env 文件是否存在
        env_file = Path(".env")
        # 根据 not env_file.exists() 选择对应业务分支。
        if not env_file.exists():
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append(
                "生产环境必须创建 .env 文件并配置所有敏感参数.请复制 .env.example 为 .env 并修改其中的配置值."
            )
            # 如果 .env 不存在,直接报错(后续检查无意义)
            raise ValueError("生产环境配置验证失败:\n" + "\n".join(f"  - {e}" for e in errors))

        # 2. 检查每个敏感配置项
        # 必须配置的密钥类配置项(不允许为空或默认值)
        required_keys = {
            "SECRET_KEY": self.SECRET_KEY,
            "JWT_SECRET_KEY": self.JWT_SECRET_KEY,
        }

        for key, value in required_keys.items():
            if not _is_env_configured(key):
                errors.append(f"{key} 未在 .env 文件或环境变量中配置")
                continue
            try:
                _validate_signing_material(key, value)
            except ValueError as exc:
                errors.append(str(exc))

        if self.JWT_SECRET_KEY.strip() == self.SECRET_KEY.strip():
            errors.append("JWT_SECRET_KEY must be independent of SECRET_KEY")

        if not _is_env_configured("JWT_REFRESH_SECRET_KEY"):
            errors.append("JWT_REFRESH_SECRET_KEY 未在 .env 文件或环境变量中配置")
        else:
            try:
                self.refresh_signing_key()
            except ValueError as exc:
                errors.append(str(exc))

        # 必须配置的数据库/缓存密码(不允许为默认值)
        password_keys = {
            "MYSQL_PASSWORD": self.MYSQL_PASSWORD,
            "REDIS_PASSWORD": self.REDIS_PASSWORD,
        }

        # 遍历 password_keys.items()，逐项执行当前集合的处理逻辑。
        for key, value in password_keys.items():
            # 根据 not _is_env_configured(key) 选择对应业务分支。
            if not _is_env_configured(key):
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"{key} 未在 .env 文件或环境变量中配置")
            # 根据 key in _INSECURE_DEFAULTS and value == _INSECURE_DEFAULTS[key] 选择对应业务分支。
            elif key in _INSECURE_DEFAULTS and value == _INSECURE_DEFAULTS[key]:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"{key} 使用了默认密码,请设置强密码")

        # CORS 配置检查
        if not _is_env_configured("CORS_ORIGINS"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("CORS_ORIGINS 未配置,默认允许所有来源(*)存在安全风险")
        # 根据 self.CORS_ORIGINS == '*' 选择对应业务分支。
        elif self.CORS_ORIGINS == "*":
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("CORS_ORIGINS 为 '*',生产环境必须配置明确的允许域名")

        # 3. 汇总错误
        # Gateway Keys are database digests protected by an independent HMAC
        # pepper. Production must never fall back to SECRET_KEY-derived material.
        if not _is_env_configured("ACCESS_KEY_PEPPERS_JSON"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("ACCESS_KEY_PEPPERS_JSON is not configured")
        # 根据 not _is_env_configured('ACCESS_KEY_ACTIVE_PEPPER_ID') 选择对应业务分支。
        if not _is_env_configured("ACCESS_KEY_ACTIVE_PEPPER_ID"):
            # 调用 append 完成当前阶段的外部交互或状态处理。
            errors.append("ACCESS_KEY_ACTIVE_PEPPER_ID is not configured")
        # 根据 self.ACCESS_KEY_PEPPERS_JSON and self.ACCESS_KEY_ACTIVE_PEPPER_ID 选择对应业务分支。
        if self.ACCESS_KEY_PEPPERS_JSON and self.ACCESS_KEY_ACTIVE_PEPPER_ID:
            # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
            try:
                # 调用 loads 获取 pepper_values，供后续业务分支继续处理。
                pepper_values = json.loads(self.ACCESS_KEY_PEPPERS_JSON)
                # 根据 not isinstance(pepper_values, dict) or not pepper_values 选择对应业务分支。
                if not isinstance(pepper_values, dict) or not pepper_values:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ValueError("pepper keyring must be a non-empty object")
                # 根据 self.ACCESS_KEY_ACTIVE_PEPPER_ID not in pepper_values 选择对应业务分支。
                if self.ACCESS_KEY_ACTIVE_PEPPER_ID not in pepper_values:
                    # 显式终止当前流程并向上层传递可识别的错误。
                    raise ValueError("active pepper id is absent from the keyring")
                # 遍历 pepper_values.items()，逐项执行当前集合的处理逻辑。
                for pepper_id, encoded_value in pepper_values.items():
                    # 根据 not isinstance(encoded_value, str) 选择对应业务分支。
                    if not isinstance(encoded_value, str):
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise ValueError(f"pepper {pepper_id} must be base64")
                    # 准备 encoded，作为当前流程的中间状态或输出数据。
                    encoded = encoded_value[7:] if encoded_value.startswith("base64:") else encoded_value
                    # 调用 b64decode 获取 material，供后续业务分支继续处理。
                    material = base64.b64decode(encoded, validate=True)
                    # 根据 len(material) < 32 选择对应业务分支。
                    if len(material) < 32:
                        # 显式终止当前流程并向上层传递可识别的错误。
                        raise ValueError(f"pepper {pepper_id} must contain at least 32 bytes")
            # 捕获当前阶段的失败并按统一错误语义向上层传递。
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                # 调用 append 完成当前阶段的外部交互或状态处理。
                errors.append(f"ACCESS_KEY_PEPPERS_JSON is invalid: {exc}")

        # 根据 errors 选择对应业务分支。
        if errors:
            # 准备 error_msg，作为当前流程的中间状态或输出数据。
            error_msg = "生产环境配置验证失败:\n" + "\n".join(f"  - {e}" for e in errors)
            # 准备 error_msg，作为当前流程的中间状态或输出数据。
            error_msg += "\n\n请参考 .env.example 文件,使用以下命令生成安全密钥:"
            # 准备 error_msg，作为当前流程的中间状态或输出数据。
            error_msg += '\n  python -c "import secrets; print(secrets.token_urlsafe(64))"'
            # 显式终止当前流程并向上层传递可识别的错误。
            raise ValueError(error_msg)

    # 业务意图：构建 MySQL 异步连接 URL,供 SQLAlchemy 异步引擎使用.
    @property
    def database_url(self) -> str:
        """构建 MySQL 异步连接 URL,供 SQLAlchemy 异步引擎使用.

        根据 MYSQL_HOST,MYSQL_PORT,MYSQL_USER,MYSQL_PASSWORD,MYSQL_DB
        配置项,生成形如 mysql+aiomysql://user:pass@host:port/db 的连接字符串.
        使用 aiomysql 驱动实现异步数据库访问,避免阻塞事件循环.

        返回:
            格式化的 MySQL 异步连接字符串
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return (
            f"mysql+aiomysql://{self.MYSQL_USER}:{self.MYSQL_PASSWORD}"
            f"@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DB}"
            f"?charset=utf8mb4"
        )


# 调用 Settings 获取 settings，供后续业务分支继续处理。
settings = Settings()
