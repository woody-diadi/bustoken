"""API worker 所有的上游 HTTP 连接池，不保存任何请求身份。"""

# 客户端只在 lifespan 内创建，避免导入或 fork 前绑定连接与事件循环。
from collections.abc import AsyncIterator

# 装配 asynccontextmanager 依赖，使 upstream_client 使用标准接口完成其职责
from contextlib import asynccontextmanager

# 装配 CookieJar, DefaultCookiePolicy 依赖，使 upstream_client 使用标准接口完成其职责
from http.cookiejar import CookieJar, DefaultCookiePolicy

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 池容量来自统一环境配置；账号、凭据与会话信息仍由每次派发提供。
from app.core.config import settings


# 请求级适配器借用同一 worker 的客户端，不能创建或关闭它。
_client: httpx.AsyncClient | None = None


def create_upstream_client(*, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """构造无身份状态的客户端；调用者负责在生命周期结束时关闭。"""
    # 空域名白名单拒绝所有 Set-Cookie，避免不同员工或上游账号共享 Cookie。
    cookies = CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))
    # 将 httpx.AsyncClient、cookies、transport、httpx.Limits、sett… 交还调用方，作为 create_upstream_client 的处理结果
    return httpx.AsyncClient(
        follow_redirects=False,
        cookies=cookies,
        limits=httpx.Limits(
            max_connections=settings.UPSTREAM_HTTP_MAX_CONNECTIONS,
            max_keepalive_connections=settings.UPSTREAM_HTTP_MAX_KEEPALIVE_CONNECTIONS,
            keepalive_expiry=settings.UPSTREAM_HTTP_KEEPALIVE_EXPIRY,
        ),
        transport=transport,
    )


def get_upstream_client() -> httpx.AsyncClient:
    """只借用已启动的共享池；未启动或已关闭时拒绝隐式重建。"""
    # 不在请求中兜底建池，否则会重新退化为每请求一个连接池。
    if _client is None or _client.is_closed:
        # 终止 get_upstream_client 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("upstream HTTP client is outside the API lifespan")
    # 将 _client 交还调用方，作为 get_upstream_client 的处理结果
    return _client


@asynccontextmanager
async def upstream_http_lifespan() -> AsyncIterator[httpx.AsyncClient]:
    """在 API worker 启停边界内持有客户端，退出时关闭所有空闲连接。"""
    # 一个进程只允许一个活动所有者，避免第二个 lifespan 覆盖在用资源。
    global _client
    # 用 _client 守住此处前置约束，不满足合法路径时立即拒绝继续
    if _client is not None:
        # 终止 upstream_http_lifespan 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("upstream HTTP client is already initialized")
    # 把资源使用限定在 create_upstream_client() 内，退出时交还上下文管理器收尾
    async with create_upstream_client() as client:
        # 保存 _client 的阶段状态，供 upstream_http_lifespan 后续判断与输出复用
        _client = client
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 client
            yield client
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 先撤销借用入口，再由 AsyncClient 上下文关闭；失败启动同样清理。
            _client = None
