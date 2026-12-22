"""Fail closed on shared limiter failure without changing quota rejection contracts."""

# 装配 asyncio 依赖，使 test_user_request_limiter 使用标准接口完成其职责
import asyncio

# 装配 SimpleNamespace 依赖，使 test_user_request_limiter 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 Any 依赖，使 test_user_request_limiter 使用标准接口完成其职责
from typing import Any

# 装配 AsyncMock 依赖，使 test_user_request_limiter 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_user_request_limiter 使用标准接口完成其职责
import pytest

# 生产准入复用共享限流错误映射。
from app.domains.accounting.gateway import GatewayError

# 复用真实实现 app.domains.accounting.gateway_limits，避免在本模块复制其规则
from app.domains.accounting.gateway_limits import acquire_user_limit

# 复用真实实现 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import UserCreateRequest, UserUpdateRequest

# 复用真实实现 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
from app.domains.platform.services.user_request_limiter import (
    UserConcurrencyExceededError,
    UserLimitBackendUnavailableError,
    UserRateLimitExceededError,
    UserRequestLease,
    UserRequestLimiter,
    get_user_request_limiter,
)


@pytest.mark.parametrize("reply", [None, [], [0], [0, 0, 0], [False, 0], ["0", 0], [9, 0], [0, 1], [2, 1]])
async def test_malformed_reply_never_grants_a_lease(reply: Any) -> None:
    """An unexpected Redis reply cannot bypass admission."""
    # 模拟后端异常协议，不能把未知响应解释为成功。
    limiter = UserRequestLimiter(SimpleNamespace(eval=AsyncMock(return_value=reply)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 malformed_reply_never_grants_a_lease 通过
    with pytest.raises(UserLimitBackendUnavailableError):
        # 等待 limiter.acquire 完成 test_malformed_reply_never_grants_a_lease 此阶段的边界操作
        await limiter.acquire(user_id=7, requests_per_minute=2, max_concurrency=1)


@pytest.mark.parametrize("backend", [None, ConnectionError("private backend"), TimeoutError("timeout")])
async def test_backend_failure_has_no_local_fallback(backend: Any) -> None:
    """Each request remains rejected while the shared backend is absent."""
    # 重复调用检验不会隐式创建本地额度，也不把底层连接详情暴露为公开错误。
    redis = None if backend is None else SimpleNamespace(eval=AsyncMock(side_effect=backend))
    # 为 backend_failure_has_no_local_fallback 准备 limiter 场景数据
    limiter = UserRequestLimiter(redis)
    # 逐轮处理 range，使 test_backend_failure_has_no_local_fallback 按声明的范围推进
    for _ in range(3):
        # 核对此路径按约定抛出异常，避免把无错误返回误判为 backend_failure_has_no_local_fallback 通过
        with pytest.raises(UserLimitBackendUnavailableError, match="shared user limiter unavailable"):
            # 等待 limiter.acquire 完成 test_backend_failure_has_no_local_fallback 此阶段的边界操作
            await limiter.acquire(user_id=7, requests_per_minute=10, max_concurrency=2)


async def test_explicit_exemption_and_cancellation_keep_their_semantics() -> None:
    """Only configured exemptions skip Redis; task cancellation still propagates."""
    # 双零配置表示明确豁免，与后端故障时放行不同。
    limiter = UserRequestLimiter(None)
    # 为 explicit_exemption_and_cancellation_keep_their_semantics 准备 lease 场景数据
    lease = await limiter.acquire(user_id=7, requests_per_minute=0, max_concurrency=0)
    # 核对 lease、UserRequestLease 满足 explicit_exemption_and_cancellation_keep_their_semantics 的预期契约
    assert lease == UserRequestLease(user_id=7, token=None, backend="none")
    # 等待 limiter.renew 完成 test_explicit_exemption_and_cancellation_keep_their_semantics 此阶段的边界操作
    await limiter.renew(lease)
    # 等待 limiter.release 完成 test_explicit_exemption_and_cancellation_keep_their_semantics 此阶段的边界操作
    await limiter.release(lease)
    # 为 explicit_exemption_and_cancellation_keep_their_semantics 准备 limiter.redis 场景数据
    limiter.redis = SimpleNamespace(eval=AsyncMock(side_effect=asyncio.CancelledError))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 explicit_exemption_and_cancellation_keep_their_semantics 通过
    with pytest.raises(asyncio.CancelledError):
        # 等待 limiter.acquire 完成 test_explicit_exemption_and_cancellation_keep_their_semantics 此阶段的边界操作
        await limiter.acquire(user_id=7, requests_per_minute=1, max_concurrency=0)


@pytest.mark.parametrize("reply", [0, None, True, [1]])
async def test_renewal_rejects_lost_or_invalid_lease(reply: Any) -> None:
    """Renewal failure reaches the request heartbeat instead of being swallowed."""
    # 丢失的共享租约不能延续上游请求。
    limiter = UserRequestLimiter(SimpleNamespace(eval=AsyncMock(return_value=reply)))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 renewal_rejects_lost_or_invalid_lease 通过
    with pytest.raises(UserLimitBackendUnavailableError):
        # 等待 limiter.renew 完成 test_renewal_rejects_lost_or_invalid_lease 此阶段的边界操作
        await limiter.renew(UserRequestLease(7, "lease", "redis"))


async def test_release_failure_preserves_completed_accounting(caplog: pytest.LogCaptureFixture) -> None:
    """Cleanup is best effort after the durable request outcome."""
    # 释放失败只记录不含秘密的告警，远端 TTL 负责最终回收。
    limiter = UserRequestLimiter(SimpleNamespace(eval=AsyncMock(side_effect=ConnectionError("private secret"))))
    # 等待 limiter.release 完成 test_release_failure_preserves_completed_accounting 此阶段的边界操作
    await limiter.release(UserRequestLease(7, "lease", "redis"))
    # 核对 caplog.text 满足 release_failure_preserves_completed_accounting 的预期契约
    assert "awaiting remote expiry" in caplog.text
    # 核对 caplog.text 满足 release_failure_preserves_completed_accounting 的预期契约
    assert "private secret" not in caplog.text


# 三种限流拒绝必须保留状态码和重试语义，不能把后端故障当成正常配额耗尽。
@pytest.mark.parametrize(
    ("cause", "code", "status", "retry"),
    [
        (UserRateLimitExceededError(17), "user_rate_exceeded", 429, 17),
        (UserConcurrencyExceededError(), "user_concurrency_exceeded", 503, None),
        (UserLimitBackendUnavailableError(), "USER_LIMIT_BACKEND_UNAVAILABLE", 503, 1),
    ],
)
async def test_shared_gateway_limiter_preserves_error_contract(
    cause: Exception, code: str, status: int, retry: int | None
) -> None:
    """The production limiter adapter preserves each public failure contract."""
    # 通过真实共享入口转换限流器错误，不再保留无生产调用的编排器包装。
    limiter = SimpleNamespace(acquire=AsyncMock(side_effect=cause))
    # 为 shared_gateway_limiter_preserves_error_contract 准备 authenticated 场景数据
    authenticated = SimpleNamespace(user=SimpleNamespace(id=9, requests_per_minute=10, max_concurrency=2))
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 shared_gateway_limiter_preserves_error_contract 通过
    with pytest.raises(GatewayError) as info:
        # 等待 acquire_user_limit 完成 test_shared_gateway_limiter_preserves_error_contract 此阶段的边界操作
        await acquire_user_limit(limiter, authenticated)
    # 同时保护错误分类、HTTP 状态和重试提示，避免清理削弱故障闭合行为。
    assert (info.value.code, info.value.status_code) == (code, status)
    # 核对 retry、getattr、info.value 满足 shared_gateway_limiter_preserves_error_contract 的预期契约
    assert getattr(info.value, "retry_after", None) == retry


async def test_redis_acquire_uses_user_scoped_atomic_script() -> None:
    """Preserve Redis keys across upgrades and only accept the success tuple."""
    # 原有键格式必须保持，否则滚动更新会产生双份限额。
    redis = SimpleNamespace(eval=AsyncMock(return_value=[0, 0]))
    # 为 redis_acquire_uses_user_scoped_atomic_script 准备 limiter 场景数据
    limiter = UserRequestLimiter(redis)
    # 为 redis_acquire_uses_user_scoped_atomic_script 准备 lease 场景数据
    lease = await limiter.acquire(user_id=42, requests_per_minute=30, max_concurrency=4)
    # 核对 lease.token、lease.backend 满足 redis_acquire_uses_user_scoped_atomic_script 的预期契约
    assert lease.backend == "redis" and lease.token
    # 核对 redis.eval.await_args.args 满足 redis_acquire_uses_user_scoped_atomic_script 的预期契约
    assert redis.eval.await_args.args[1:4] == (2, "gateway:user:42:rpm", "gateway:user:42:concurrency")


def test_user_limit_request_fields_validate_bounds() -> None:
    """Keep public settings validation and explicit exemptions unchanged."""
    # 负数由接口校验拒绝，默认双零仍保留现有豁免含义。
    created = UserCreateRequest(username="employee", password="secret")
    # 核对 created.requests_per_minute、created.max_concurrency 满足 user_limit_request_fields_validate_bounds 的预期契约
    assert created.requests_per_minute == 0 and created.max_concurrency == 0
    # 核对 UserUpdateRequest(…).max_concurrency、UserUpdateRequest 满足 user_limit_request_fields_validate_bounds 的预期契约
    assert UserUpdateRequest(requests_per_minute=60, max_concurrency=3).max_concurrency == 3
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 user_limit_request_fields_validate_bounds 通过
    with pytest.raises(ValidationError):
        # 调用 UserUpdateRequest 完成 test_user_limit_request_fields_validate_bounds 此阶段的边界操作
        UserUpdateRequest(requests_per_minute=-1)
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 user_limit_request_fields_validate_bounds 通过
    with pytest.raises(ValidationError):
        # 调用 UserUpdateRequest 完成 test_user_limit_request_fields_validate_bounds 此阶段的边界操作
        UserUpdateRequest(max_concurrency=-1)


def test_runtime_service_is_shared_without_local_counters() -> None:
    """Service reuse must not allocate another limit namespace."""
    # 单例保留客户端装配复用，限额状态不再落在进程内。
    assert get_user_request_limiter(None) is get_user_request_limiter(None)
