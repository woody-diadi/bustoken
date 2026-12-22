"""Redis pool settings and service-failure compatibility contracts."""

# 配置验证不连接服务；故障替身只用于确认池等待与服务错误的策略边界。
from types import SimpleNamespace

# 装配 AsyncMock, Mock 依赖，使 test_redis_pool_config 使用标准接口完成其职责
from unittest.mock import AsyncMock, Mock

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_redis_pool_config 使用标准接口完成其职责
import pytest

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.exceptions import ConnectionError as RedisConnectionError

# 依赖 redis 的正式接口处理共享缓存与跨进程状态
from redis.exceptions import TimeoutError as RedisTimeoutError

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import Settings

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client


def test_redis_pool_defaults_and_environment_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read positive per-process limits from the same environment as deployment."""
    # 不读取开发者 .env，确保默认值与环境覆盖能够独立验证。
    monkeypatch.delenv("REDIS_MAX_CONNECTIONS", raising=False)
    # 为 redis_pool_defaults_and_environment_overrides 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.delenv("REDIS_POOL_TIMEOUT", raising=False)
    # 为 redis_pool_defaults_and_environment_overrides 准备 defaults 场景数据
    defaults = Settings(_env_file=None, DEBUG=True)
    # 核对 defaults.REDIS_MAX_CONNECTIONS、defaults.REDIS_POOL_TIMEOUT 满足 redis_pool_defaults_and_environment_overrides 的预…
    assert (defaults.REDIS_MAX_CONNECTIONS, defaults.REDIS_POOL_TIMEOUT) == (20, 5.0)
    # 运维可以独立调整容量与排队时长，秒数允许小数。
    monkeypatch.setenv("REDIS_MAX_CONNECTIONS", "37")
    # 为 redis_pool_defaults_and_environment_overrides 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setenv("REDIS_POOL_TIMEOUT", "1.25")
    # 为 redis_pool_defaults_and_environment_overrides 准备 configured 场景数据
    configured = Settings(_env_file=None, DEBUG=True)
    # 核对 configured.REDIS_MAX_CONNECTIONS、configured.REDIS_POOL_TIMEOUT 满足 redis_pool_defaults_and_environment_override…
    assert (configured.REDIS_MAX_CONNECTIONS, configured.REDIS_POOL_TIMEOUT) == (37, 1.25)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("REDIS_MAX_CONNECTIONS", "0"),
        ("REDIS_MAX_CONNECTIONS", "-1"),
        ("REDIS_MAX_CONNECTIONS", "1.5"),
        ("REDIS_POOL_TIMEOUT", "0"),
        ("REDIS_POOL_TIMEOUT", "-1"),
        ("REDIS_POOL_TIMEOUT", "301"),
        ("REDIS_POOL_TIMEOUT", "inf"),
        ("REDIS_POOL_TIMEOUT", "nan"),
    ],
)
def test_redis_pool_rejects_unbounded_settings(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    """Invalid deployment values fail before creating an unbounded pool."""
    # 通过真实环境变量解析，避免只验证字段定义而遗漏配置接入。
    monkeypatch.setenv(name, value)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 redis_pool_rejects_unbounded_settings 通过
    with pytest.raises(ValidationError) as caught:
        # 调用 Settings 完成 test_redis_pool_rejects_unbounded_settings 此阶段的边界操作
        Settings(_env_file=None, DEBUG=True)
    # 核对 any、error、name、caught.value.errors 满足 redis_pool_rejects_unbounded_settings 的预期契约
    assert any(error["loc"] == (name,) for error in caught.value.errors())


@pytest.mark.parametrize(
    "failure",
    [
        RedisConnectionError("network unavailable"),
        RedisTimeoutError("command timed out"),
        RedisConnectionError("No connection available."),
    ],
)
async def test_service_failures_keep_existing_local_ip_protection(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    """Only the library's pool-timeout contract changes the fallback policy."""
    # 同文案但没有池等待超时原因的连接错误也不能被误判为池繁忙。
    client = SimpleNamespace(eval=AsyncMock(side_effect=failure))
    # 为 service_failures_keep_existing_local_ip_protection 准备 (reset, memory) 场景数据
    reset, memory = AsyncMock(), Mock(return_value=True)
    # 为 service_failures_keep_existing_local_ip_protection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "get_redis", AsyncMock(return_value=client))
    # 为 service_failures_keep_existing_local_ip_protection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "reset_redis", reset)
    # 为 service_failures_keep_existing_local_ip_protection 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_memory_rate_limit_check", memory)
    # 服务故障保留原恢复入口与 IP 本地保护，不修改用户额度的故障拒绝规则。
    assert await redis_client.rate_limit_check("failure", 10, 60)
    # 核对 service_failures_keep_existing_local_ip_protection 的调用或失败契约，防止仅返回成功而漏验副作用
    reset.assert_awaited_once()
    # 核对 service_failures_keep_existing_local_ip_protection 的调用或失败契约，防止仅返回成功而漏验副作用
    memory.assert_called_once_with("failure", 10, 60)
