"""
IP地址获取工具模块

提供统一的客户端 IP 获取函数，供白名单和限流共用。

来源信任仅由 ASGI 服务器处理。生产 Uvicorn 只信任本机 Nginx 的
代理头，应用读取其规范化后的 client，不重新解释任何客户端请求头。
"""

# 模块说明：实现 ip_utils 的职责、边界和可观察行为。

# 装配 Request 依赖，使 ip_utils 使用标准接口完成其职责
from starlette.requests import Request


# 业务意图：从可信来源获取客户端IP地址.
def get_client_ip(request: Request) -> str | None:
    """
    返回 ASGI 服务器已验证代理信任后的客户端地址。

    直连时使用连接对端；经受信任代理时，Uvicorn 先处理转发链。
    原始 X-Real-IP、X-Forwarded-For 不得覆盖该身份。

    Args:
        request: FastAPI/Starlette 请求对象

    Returns:
        客户端IP地址字符串,无法获取时返回None
    """
    # 将 request.client、request.client.host 交还调用方，作为 get_client_ip 的处理结果
    return request.client.host if request.client else None
