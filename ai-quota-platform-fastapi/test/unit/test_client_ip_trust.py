"""Exercise the real ASGI server's trusted-proxy handling before IP policy."""

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI, Request

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_client_ip_trust 使用标准接口完成其职责
import pytest

# 装配 ProxyHeadersMiddleware 依赖，使 test_client_ip_trust 使用标准接口完成其职责
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

# 复用真实实现 app.core.ip_utils，避免在本模块复制其规则
from app.core.ip_utils import get_client_ip


# 验证 client_ip_uses_only_server_normalized_identity 场景，使用独立测试输入和断言
@pytest.mark.parametrize(
    ('peer', 'headers', 'expected'),
    [
        ('203.0.113.10', {'X-Real-IP': '192.0.2.44'}, '203.0.113.10'),
        ('203.0.113.10', {'X-Forwarded-For': '192.0.2.44'}, '203.0.113.10'),
        ('127.0.0.1', {'X-Forwarded-For': '203.0.113.10', 'X-Real-IP': '192.0.2.44'}, '203.0.113.10'),
        ('127.0.0.1', {'X-Forwarded-For': '192.0.2.44, 203.0.113.10', 'X-Real-IP': '192.0.2.44'}, '203.0.113.10'),
        ('::1', {'X-Forwarded-For': '2001:db8::10', 'X-Real-IP': '192.0.2.44'}, '2001:db8::10'),
        ('127.0.0.1', {'X-Real-IP': '192.0.2.44'}, '127.0.0.1'),
        (None, {'X-Real-IP': '192.0.2.44'}, None),
    ],
)
async def test_client_ip_uses_only_server_normalized_identity(peer, headers, expected):
    # 为 client_ip_uses_only_server_normalized_identity 准备 app 场景数据
    app = FastAPI()

    # 定义异步函数 identity，接收 request
    @app.get('/identity')
    async def identity(request: Request):
        # 将 get_client_ip、request 交还调用方，作为 identity 的处理结果
        return {'ip': get_client_ip(request)}

    # 为 client_ip_uses_only_server_normalized_identity 准备 server 场景数据
    server = ProxyHeadersMiddleware(app, trusted_hosts=['127.0.0.1', '::1'])
    # 为 client_ip_uses_only_server_normalized_identity 准备 transport 场景数据
    transport = httpx.ASGITransport(app=server, client=(peer, 1234) if peer else None)
    # 把资源使用限定在 httpx.AsyncClient(transport=transport, base_url='… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=transport, base_url='https://test') as client:
        # 保留 response 的实际执行结果，供 client_ip_uses_only_server_normalized_identity 核对行为
        response = await client.get('/identity', headers=headers)
    # 核对 response.json、expected 满足 client_ip_uses_only_server_normalized_identity 的预期契约
    assert response.json() == {'ip': expected}
