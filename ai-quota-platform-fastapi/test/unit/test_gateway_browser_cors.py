"""Browser clients can send the authentication and idempotency headers the gateway supports."""

# 模块说明：实现 test_gateway_browser_cors 的职责、边界和可观察行为。

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.middleware.cors import CORSMiddleware

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.responses import JSONResponse

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_gateway_browser_cors 使用标准接口完成其职责
import pytest

# 装配 main 依赖，使 test_gateway_browser_cors 使用标准接口完成其职责
from app import main

# 复用真实实现 app.core.middleware，避免在本模块复制其规则
from app.core.middleware import RequestLogMiddleware, TraceMiddleware


# 业务意图：Exercise the production CORS configuration without starting database-backed middleware.
@pytest.mark.asyncio
async def test_gateway_cors_allows_protocol_and_idempotency_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the production CORS configuration without starting database-backed middleware."""
    # 入口追踪和完成日志包住 CORS；CORS 仍必须位于容量和框架异常处理之外。
    monkeypatch.setattr(main, "PROCESS_ROLE", "gateway")
    # 为 gateway_cors_allows_protocol_and_idempotency_headers 准备 application 场景数据
    application = main.create_app()
    # 核对 application.state.request_audit_enabled、application.state.servic… 满足 gateway_cors_allows_protocol_and_idempote…
    assert application.state.service_role == "gateway" and application.state.request_audit_enabled
    # 为 gateway_cors_allows_protocol_and_idempotency_headers 准备 stack 场景数据
    stack = application.build_middleware_stack()
    # 核对 isinstance、stack、TraceMiddleware 满足 gateway_cors_allows_protocol_and_idempotency_headers 的预期契约
    assert isinstance(stack, TraceMiddleware)
    # 核对 isinstance、stack.app、RequestLogMiddleware 满足 gateway_cors_allows_protocol_and_idempotency_headers 的预期契约
    assert isinstance(stack.app, RequestLogMiddleware)
    # 为 gateway_cors_allows_protocol_and_idempotency_headers 准备 middleware 场景数据
    middleware = stack.app.app
    # 核对 isinstance、middleware、CORSMiddleware 满足 gateway_cors_allows_protocol_and_idempotency_headers 的预期契约
    assert isinstance(middleware, CORSMiddleware)
    # 仅替换此测试实例的下游路由，沿用真实 CORS 配置而不启动数据库相关业务。
    application = FastAPI()
    # 为 gateway_cors_allows_protocol_and_idempotency_headers 准备 middleware.app 场景数据
    middleware.app = application

    # 业务意图：返回项目采用的追踪头，验证跨域客户端可读。
    @application.get("/probe")
    async def probe() -> JSONResponse:
        """返回项目采用的追踪头，验证跨域客户端可读。"""
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return JSONResponse({}, headers={"X-Trace-ID": "qa-trace"})

    # 使用实际允许来源发起预检，避免环境配置不同造成误判。
    origins = middleware.allow_origins
    # 准备 origin，作为当前流程的中间状态或输出数据。
    origin = "http://localhost:3000" if "*" in origins else origins[0]
    # 发送真实 ASGI 预检和响应，验证生产 CORS 的请求头许可与响应头可读性。
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=middleware), base_url="http://api.test") as client:
        # 调用 options 获取 result，供后续业务分支继续处理。
        result = await client.options(
            "/v1/chat/completions",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type,idempotency-key,x-api-key,anthropic-version",
            },
        )
        # 调用 get 获取 actual，供后续业务分支继续处理。
        actual = await client.get("/probe", headers={"Origin": origin})
    # 保证内部不变量成立，避免无效状态继续传播。
    assert result.status_code == 200, result.text
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "idempotency-key" in result.headers["access-control-allow-headers"].lower()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert "x-trace-id" in actual.headers["access-control-expose-headers"].lower()
    # 保证内部不变量成立，避免无效状态继续传播。
    assert actual.headers["x-trace-id"] == "qa-trace"
