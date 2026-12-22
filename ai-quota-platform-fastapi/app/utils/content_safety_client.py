"""Worker-owned cloud safety HTTP pool without persistent request identity."""

# Create resources only within the API lifespan, after worker startup.
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 content_safety_client 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 CookieJar, DefaultCookiePolicy 依赖，使 content_safety_client 使用标准接口完成其职责
from http.cookiejar import CookieJar, DefaultCookiePolicy

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# Cloud checks have their own connection budget, independent of model/SSE traffic.
from app.core.config import settings


# Request handlers borrow this client and must never close it themselves.
_client: httpx.AsyncClient | None = None


def create_content_safety_client(*, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """Build an identity-free pool; the lifespan owns its cleanup."""
    # Reject every Set-Cookie so one tenant's response cannot affect the next request.
    cookies = CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))
    # 将 httpx.AsyncClient、cookies、transport、httpx.Limits、sett… 交还调用方，作为 create_content_safety_client 的处理结果
    return httpx.AsyncClient(
        follow_redirects=False,
        cookies=cookies,
        limits=httpx.Limits(
            max_connections=settings.CONTENT_SAFETY_HTTP_MAX_CONNECTIONS,
            max_keepalive_connections=settings.CONTENT_SAFETY_HTTP_MAX_KEEPALIVE_CONNECTIONS,
            keepalive_expiry=settings.CONTENT_SAFETY_HTTP_KEEPALIVE_EXPIRY,
        ),
        transport=transport,
    )


def get_content_safety_client() -> httpx.AsyncClient:
    """Borrow the active worker pool without implicitly constructing a replacement."""
    # Fail through the caller's existing cloud failure policy outside a valid lifespan.
    if _client is None or _client.is_closed:
        # 终止 get_content_safety_client 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("content safety HTTP client is outside the API lifespan")
    # 将 _client 交还调用方，作为 get_content_safety_client 的处理结果
    return _client


@asynccontextmanager
async def content_safety_http_lifespan() -> AsyncIterator[httpx.AsyncClient]:
    """Own one pool per worker and close it on normal or exceptional shutdown."""
    # A second owner cannot overwrite resources that may still serve requests.
    global _client
    # 用 _client 守住此处前置约束，不满足合法路径时立即拒绝继续
    if _client is not None:
        # 终止 content_safety_http_lifespan 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("content safety HTTP client is already initialized")
    # 把资源使用限定在 create_content_safety_client() 内，退出时交还上下文管理器收尾
    async with create_content_safety_client() as client:
        # 保存 _client 的阶段状态，供 content_safety_http_lifespan 后续判断与输出复用
        _client = client
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 client
            yield client
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Withdraw the borrower before closing; later startups get a fresh pool.
            _client = None
