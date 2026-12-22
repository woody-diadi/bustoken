"""Redis cleanup must close owned pools during shutdown and failed reconnect."""

# 装配 SimpleNamespace 依赖，使 test_redis_resource_cleanup 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_redis_resource_cleanup 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 装配 pytest 依赖，使 test_redis_resource_cleanup 使用标准接口完成其职责
import pytest

# 复用真实实现 app.utils，避免在本模块复制其规则
from app.utils import redis_client


@pytest.mark.parametrize("operation", ["close_redis", "reset_redis"])
@pytest.mark.parametrize("failure", [False, True])
async def test_owned_pool_is_released_even_when_client_close_fails(
    monkeypatch: pytest.MonkeyPatch, operation: str, failure: bool
) -> None:
    """Disconnect the pool after client cleanup failures without leaking details."""
    # 自建池不由 Redis 默认自动关闭，异常也必须执行池回收。
    client = SimpleNamespace(aclose=AsyncMock(side_effect=RuntimeError("private") if failure else None))
    # 为 owned_pool_is_released_even_when_client_close_fails 准备 pool 场景数据
    pool = SimpleNamespace(disconnect=AsyncMock())
    # 为 owned_pool_is_released_even_when_client_close_fails 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_redis_pool", client)
    # 为 owned_pool_is_released_even_when_client_close_fails 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_connection_pool", pool)
    # 为 owned_pool_is_released_even_when_client_close_fails 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_last_reconnect_attempt", 99)
    # 等待 getattr(…) 完成 test_owned_pool_is_released_even_when_client_close_fails 此阶段的边界操作
    await getattr(redis_client, operation)()
    # 核对 owned_pool_is_released_even_when_client_close_fails 的调用或失败契约，防止仅返回成功而漏验副作用
    client.aclose.assert_awaited_once()
    # 核对 owned_pool_is_released_even_when_client_close_fails 的调用或失败契约，防止仅返回成功而漏验副作用
    pool.disconnect.assert_awaited_once()
    # 核对 redis_client._redis_pool 满足 owned_pool_is_released_even_when_client_close_fails 的预期契约
    assert redis_client._redis_pool is None
    # 核对 redis_client._connection_pool 满足 owned_pool_is_released_even_when_client_close_fails 的预期契约
    assert redis_client._connection_pool is None
    # 依据 operation 区分处理路径，保证 test_owned_pool_is_released_even_when_client_close_fails 只执行适用分支
    if operation == "reset_redis":
        # 核对 redis_client._last_reconnect_attempt 满足 owned_pool_is_released_even_when_client_close_fails 的预期契约
        assert redis_client._last_reconnect_attempt == 0


async def test_failed_ping_closes_new_client_and_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    """Failed startup probes cannot leak a pool on each retry."""
    # 控制建连入口而非真实服务，验证失败路径会调用同一清理方法。
    pool = SimpleNamespace(disconnect=AsyncMock())
    # 为 failed_ping_closes_new_client_and_pool 准备 client 场景数据
    client = SimpleNamespace(ping=AsyncMock(side_effect=ConnectionError()), aclose=AsyncMock())
    # 为 failed_ping_closes_new_client_and_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    # 为 failed_ping_closes_new_client_and_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_connection_pool", None)
    # 为 failed_ping_closes_new_client_and_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client, "_last_reconnect_attempt", 0)
    # 为 failed_ping_closes_new_client_and_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client.settings, "REDIS_COMMAND_LOG", False)
    # 新建的等待型池同样归应用所有，初始探活失败时必须回收。
    monkeypatch.setattr(redis_client.BlockingConnectionPool, "from_url", lambda *args, **kwargs: pool)
    # 为 failed_ping_closes_new_client_and_pool 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(redis_client.aioredis, "Redis", lambda **kwargs: client)
    # 核对 redis_client.get_redis 满足 failed_ping_closes_new_client_and_pool 的预期契约
    assert await redis_client.get_redis() is None
    # 核对 failed_ping_closes_new_client_and_pool 的调用或失败契约，防止仅返回成功而漏验副作用
    client.aclose.assert_awaited_once()
    # 核对 failed_ping_closes_new_client_and_pool 的调用或失败契约，防止仅返回成功而漏验副作用
    pool.disconnect.assert_awaited_once()
