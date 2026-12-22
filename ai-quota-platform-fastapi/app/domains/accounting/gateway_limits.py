"""Shared user-admission error mapping for both gateway execution paths."""

# Keep protocol responses consistent without making the platform limiter depend on accounting.
from typing import Any

# 复用共享边界 app.domains.accounting.gateway，避免在本模块复制其规则
from app.domains.accounting.gateway import GatewayError

# 复用共享边界 app.domains.platform.services.user_request_limiter，避免在本模块复制其规则
from app.domains.platform.services.user_request_limiter import (
    UserConcurrencyExceededError,
    UserLimitBackendUnavailableError,
    UserRateLimitExceededError,
)


async def acquire_user_limit(limiter: Any, authenticated: Any) -> Any:
    """Acquire a shared lease and map every rejection before upstream dispatch."""
    # The authenticated local user's limits are authoritative; clients cannot override them.
    try:
        # 将 limiter.acquire、authenticated.user.id、authenticated.u… 交还调用方，作为 acquire_user_limit 的处理结果
        return await limiter.acquire(
            user_id=authenticated.user.id,
            requests_per_minute=authenticated.user.requests_per_minute,
            max_concurrency=authenticated.user.max_concurrency,
        )
    # 捕获此处列出的异常，按该分支的规则处理失败
    except UserRateLimitExceededError as cause:
        # Preserve the Redis window hint when the quota itself has been exhausted.
        error = GatewayError("user_rate_exceeded", status_code=429)
        # 保存 error.retry_after 的阶段状态，供 acquire_user_limit 后续判断与输出复用
        error.retry_after = cause.retry_after
        # 终止 acquire_user_limit 此条失败路径，将异常交给调用方决定后续处理
        raise error from None
    # 捕获此处列出的异常，按该分支的规则处理失败
    except UserConcurrencyExceededError:
        # 终止 acquire_user_limit 此条失败路径，将异常交给调用方决定后续处理
        raise GatewayError("user_concurrency_exceeded", status_code=503) from None
    # 捕获此处列出的异常，按该分支的规则处理失败
    except UserLimitBackendUnavailableError:
        # A dependency failure is retryable but must not masquerade as a fresh local allowance.
        error = GatewayError("USER_LIMIT_BACKEND_UNAVAILABLE", status_code=503)
        # 保存 error.retry_after 的阶段状态，供 acquire_user_limit 后续判断与输出复用
        error.retry_after = 1
        # 终止 acquire_user_limit 此条失败路径，将异常交给调用方决定后续处理
        raise error from None
