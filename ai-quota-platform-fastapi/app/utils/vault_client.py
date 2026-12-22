"""Worker-owned Vault connections, without cached tokens or decrypted credentials."""

# 装配 asyncio 依赖，使 vault_client 使用标准接口完成其职责
import asyncio

# 装配 AsyncIterator 依赖，使 vault_client 使用标准接口完成其职责
from collections.abc import AsyncIterator

# 装配 AsyncExitStack, asynccontextmanager 依赖，使 vault_client 使用标准接口完成其职责
from contextlib import AsyncExitStack, asynccontextmanager

# 装配 CookieJar, DefaultCookiePolicy 依赖，使 vault_client 使用标准接口完成其职责
from http.cookiejar import CookieJar, DefaultCookiePolicy

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx


class VaultClients:
    """Bound aggregate Vault I/O across independently verified TLS transports."""

    # 定义函数 __init__，接收 self, stack
    def __init__(self, stack: AsyncExitStack) -> None:
        # Eight active operations total, including concurrent calls across TLS mode changes.
        self.stack = stack
        # 经 asyncio.Semaphore 取得 self.capacity，供 __init__ 后续步骤使用
        self.capacity = asyncio.Semaphore(8)
        # 为 __init__ 固定 self.clients 的成员与顺序，后续处理以此集合为边界
        self.clients: dict[bool, httpx.AsyncClient] = {}

    def client(self, verify: bool) -> httpx.AsyncClient:
        """Lazily create at most one transport per TLS mode in the owning worker."""
        # No await between lookup and publication; tokens and namespaces remain per-request headers.
        if verify not in self.clients:
            # 经 create_vault_client 取得 client，供 client 后续步骤使用
            client = create_vault_client(verify=verify)
            # 调用 self.stack.push_async_callback 完成 client 此阶段的边界操作
            self.stack.push_async_callback(client.aclose)
            # 保存 self.clients[verify] 的阶段状态，供 client 后续判断与输出复用
            self.clients[verify] = client
        # 将 self.clients、verify 交还调用方，作为 client 的处理结果
        return self.clients[verify]


# 保存 _owner 的阶段状态，供 vault_client 后续判断与输出复用
_owner: VaultClients | None = None


def create_vault_client(*, verify: bool, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """Create a bounded transport that rejects cookies and redirects."""
    # One token/namespace must never inherit another response's identity through Set-Cookie.
    return httpx.AsyncClient(
        verify=verify,
        follow_redirects=False,
        cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])),
        limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
        transport=transport,
    )


@asynccontextmanager
async def vault_http_client(*, verify: bool, timeout: float) -> AsyncIterator[httpx.AsyncClient]:
    """Borrow worker-owned connections; standalone commands own an ephemeral client."""
    # 保存 owner 的阶段状态，供 vault_http_client 后续判断与输出复用
    owner = _owner
    # 依据 owner 区分处理路径，保证 vault_http_client 只执行适用分支
    if owner is None:
        # Administrative commands and tests cannot leave an unowned global pool alive.
        async with create_vault_client(verify=verify) as client:
            # 向调用方逐项交付 client
            yield client
        # 在 vault_http_client 此路径结束处理，避免落入后续不适用的操作
        return
    # Queueing cannot silently exceed the same pool-wait budget previously enforced by HTTPX.
    try:
        # 把资源使用限定在 asyncio.timeout(timeout) 内，退出时交还上下文管理器收尾
        async with asyncio.timeout(timeout):
            # 等待 owner.capacity.acquire 完成 vault_http_client 此阶段的边界操作
            await owner.capacity.acquire()
    # 捕获此处列出的异常，按该分支的规则处理失败
    except TimeoutError:
        # 终止 vault_http_client 此条失败路径，将异常交给调用方决定后续处理
        raise httpx.PoolTimeout("Vault connection capacity timed out") from None
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 owner.client(verify)
        yield owner.client(verify)
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 调用 owner.capacity.release 完成 vault_http_client 此阶段的边界操作
        owner.capacity.release()


@asynccontextmanager
async def vault_http_lifespan() -> AsyncIterator[None]:
    """Close transports after API requests or Poller jobs have drained."""
    # 明确修改模块级状态 _owner
    global _owner
    # 用 _owner 守住此处前置约束，不满足合法路径时立即拒绝继续
    if _owner is not None:
        # 终止 vault_http_lifespan 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("Vault HTTP resources are already initialized")
    # 把资源使用限定在 AsyncExitStack() 内，退出时交还上下文管理器收尾
    async with AsyncExitStack() as stack:
        # 经 VaultClients 取得 _owner，供 vault_http_lifespan 后续步骤使用
        _owner = VaultClients(stack)
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 向调用方逐项交付 空值
            yield
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # Later startups must not inherit closed clients or another event loop's semaphore.
            _owner = None
