"""Exercise middleware through its real ASGI boundary without a network server."""

# The adapter preserves the test request's receive stream and shared state.
from collections.abc import Awaitable, Callable

# 装配 Request 依赖，使 asgi_middleware 使用标准接口完成其职责
from starlette.requests import Request

# 装配 Response 依赖，使 asgi_middleware 使用标准接口完成其职责
from starlette.responses import Response

# 装配 ASGIApp, Message, Receive, Scope, Send 依赖，使 asgi_middleware 使用标准接口完成其职责
from starlette.types import ASGIApp, Message, Receive, Scope, Send


async def dispatch(
    middleware: Callable[[ASGIApp], ASGIApp], request: Request, endpoint: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Return emitted headers/body so short circuits and downstream responses share assertions."""
    # Direct ASGI invocation also covers consumed request-body replay, unlike dispatch-only tests.
    messages: list[Message] = []

    # 定义异步函数 app，接收 scope, receive, send
    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        # A router constructs a fresh Request; no private body cache crosses the middleware boundary.
        response = await endpoint(Request(scope, receive))
        # 等待 response 完成 app 此阶段的边界操作
        await response(scope, receive, send)

    # 定义异步函数 send，接收 message
    async def send(message: Message) -> None:
        # Copy mutable headers because outer wrappers may edit the start message in place.
        messages.append({**message, "headers": list(message.get("headers", []))})

    # Ordinary test endpoints return bounded JSON; streaming behavior has separate backpressure tests.
    await middleware(app)(request.scope, request.receive, send)
    # 为 dispatch 准备 start 场景数据
    start = next(message for message in messages if message["type"] == "http.response.start")
    # 保留 response 的实际执行结果，供 dispatch 核对行为
    response = Response(
        b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body"),
        status_code=start["status"],
    )
    # 保留 response.raw_headers 的实际执行结果，供 dispatch 核对行为
    response.raw_headers = start["headers"]
    # 将 response 交还调用方，作为 dispatch 的处理结果
    return response
